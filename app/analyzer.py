from typing import Dict, Any

TRADE_WINDOW_MS = 5000  # 5 saniye içinde katil düşürülürse TRADED

def get_phase(time_ms: int, plant_ms: int | None) -> str:
    if plant_ms is not None and time_ms >= plant_ms:
        return "Round Sonu (Post-Plant)"
    if time_ms <= 25000:
        return "Round Başı (0-25s)"
    if time_ms <= 65000:
        return "Round Ortası (25-65s)"
    return "Round Sonu (65s+)"

def parse_and_analyze_match(raw_json: Dict[str, Any], target_player_or_team: str = "F4LD3X") -> Dict[str, Any]:
    data = raw_json.get("data", {})
    metadata = data.get("metadata", {})
    segments = data.get("segments", [])

    map_name = metadata.get("mapName", "Bilinmeyen Harita")

    # 1. Oyuncuları, ajanlarını ve takımlarını (Red / Blue) çıkar
    players_info = {}
    our_team_id = None

    for seg in segments:
        if seg.get("type") == "player-summary":
            attr = seg.get("attributes", {})
            meta = seg.get("metadata", {})
            stats = seg.get("stats", {})
            p_name = attr.get("platformUserIdentifier") or meta.get("platformInfo", {}).get("platformUserHandle")
            team_id = meta.get("teamId")
            agent = meta.get("agentName", "Agent")

            kills_val = int(stats.get("kills", {}).get("value", 0))
            deaths_val = int(stats.get("deaths", {}).get("value", 0))
            assists_val = int(stats.get("assists", {}).get("value", 0))

            if p_name:
                players_info[p_name] = {
                    "name": p_name,
                    "team": team_id,
                    "agent": agent,
                    "kills": kills_val,
                    "deaths": deaths_val,
                    "assists": assists_val
                }
                if target_player_or_team.lower() in p_name.lower():
                    our_team_id = team_id

    if not our_team_id and players_info:
        our_team_id = next(iter(players_info.values()))["team"]

    our_roster = {info["name"] for info in players_info.values() if info["team"] == our_team_id}

    # 2. Round bilgilerini (kazanan, taraf, spike plant) ve kill eventlerini grupla
    rounds_meta = {}
    kills_by_round = {}

    for seg in segments:
        seg_type = seg.get("type")
        attr = seg.get("attributes", {})
        meta = seg.get("metadata", {})
        r_num = attr.get("round")

        if r_num is None:
            continue
        r_num = int(r_num)

        if seg_type == "round-summary":
            rounds_meta.setdefault(r_num, {"won_by_us": False, "side": "", "plant_time_ms": None})
            plant_info = meta.get("plant")
            if isinstance(plant_info, dict) and plant_info.get("roundTime") is not None:
                rounds_meta[r_num]["plant_time_ms"] = int(plant_info["roundTime"])

        elif seg_type == "player-round":
            if meta.get("teamId") == our_team_id:
                rounds_meta.setdefault(r_num, {"won_by_us": False, "side": "", "plant_time_ms": None})
                rounds_meta[r_num]["won_by_us"] = bool(meta.get("hasWon", False))
                rounds_meta[r_num]["side"] = meta.get("teamSide", "")

        elif seg_type == "player-round-kills":
            killer_name = attr.get("platformUserIdentifier")
            victim_name = attr.get("opponentPlatformUserIdentifier")
            time_ms = meta.get("roundTime", 0)
            weapon = meta.get("weaponName", "")

            if killer_name and victim_name:
                kills_by_round.setdefault(r_num, []).append({
                    "killer": killer_name,
                    "victim": victim_name,
                    "time_ms": int(time_ms),
                    "weapon": weapon
                })

    # 3. Oyuncu istatistik sözlüğünü başlat
    analyzed_rounds = []
    player_stats_summary = {
        p: {
            "agent": players_info[p]["agent"],
            "kills": players_info[p]["kills"],
            "deaths": players_info[p]["deaths"],
            "assists": players_info[p]["assists"],
            "fk": 0,
            "fd": 0,
            "total_deaths": 0,
            "traded_deaths": 0,
            "untraded_deaths": 0,
            "untraded_opening_deaths": 0,
            "advantage_throw_deaths": 0,
            "clutch_wins": 0,
            "clutch_losses": 0,
            "clutch_total": 0,
            "clutch_win_pct": 0.0,
            "by_phase": {
                "Round Başı (0-25s)": [0, 0],
                "Round Ortası (25-65s)": [0, 0],
                "Round Sonu": [0, 0]
            },
            "by_side": {
                "Attack": {"traded": 0, "untraded": 0, "untraded_open": 0, "adv_err": 0},
                "Defense": {"traded": 0, "untraded": 0, "untraded_open": 0, "adv_err": 0}
            }
        }
        for p in our_roster
    }

    man_adv_losses = []
    man_disadv_wins = []
    untraded_openings = []
    side_summary = {
        "Attack": {"rounds": 0, "wins": 0, "adv_losses": 0, "disadv_wins": 0, "untraded_open": 0},
        "Defense": {"rounds": 0, "wins": 0, "adv_losses": 0, "disadv_wins": 0, "untraded_open": 0}
    }

    # 4. Her roundu tek tek analiz et
    for r_num in sorted(rounds_meta.keys()):
        r_info = rounds_meta[r_num]
        won_by_us = r_info["won_by_us"]
        plant_ms = r_info["plant_time_ms"]
        side = r_info.get("side") if r_info.get("side") in ("Attack", "Defense") else "Attack"

        side_summary[side]["rounds"] += 1
        if won_by_us:
            side_summary[side]["wins"] += 1

        r_kills = sorted(kills_by_round.get(r_num, []), key=lambda x: x["time_ms"])

        alive_us_set = set(our_roster)
        them_alive = 5
        adv_states = []
        disadv_states = []
        round_deaths = []
        round_mistakes = []

        clutch_player = None
        clutch_situation = None

        for idx, k in enumerate(r_kills):
            killer = k["killer"]
            victim = k["victim"]
            t_ms = k["time_ms"]
            phase = get_phase(t_ms, plant_ms)
            phase_key = "Round Sonu" if "Round Sonu" in phase else phase

            # First Kill / First Death takibi
            if idx == 0:
                if killer in our_roster and killer in player_stats_summary:
                    player_stats_summary[killer]["fk"] += 1
                if victim in our_roster and victim in player_stats_summary:
                    player_stats_summary[victim]["fd"] += 1

            # Trade kontrolü (5 saniye içinde katil öldü mü?)
            is_traded = False
            trader = None
            for nk in r_kills[idx + 1:]:
                if nk["time_ms"] - t_ms <= TRADE_WINDOW_MS:
                    if nk["victim"] == killer:
                        is_traded = True
                        trader = nk["killer"]
                        break
                else:
                    break

            us_alive_before = len(alive_us_set)

            if victim in our_roster:
                state_before = f"{us_alive_before}v{them_alive}"
                is_last_alive = (us_alive_before == 1)
                is_opening = (idx == 0)

                if victim in player_stats_summary:
                    ps = player_stats_summary[victim]
                    ps["total_deaths"] += 1
                    if not is_last_alive:
                        if is_traded:
                            ps["traded_deaths"] += 1
                            ps["by_phase"][phase_key][0] += 1
                            ps["by_side"][side]["traded"] += 1
                        else:
                            ps["untraded_deaths"] += 1
                            ps["by_phase"][phase_key][1] += 1
                            ps["by_side"][side]["untraded"] += 1

                    if is_opening and not is_traded:
                        ps["untraded_opening_deaths"] += 1
                        ps["by_side"][side]["untraded_open"] += 1

                if is_opening and not is_traded:
                    msg = f"Takassız Açılış Ölümü ({t_ms/1000:.1f}s - {phase} | {k['weapon']})"
                    round_mistakes.append({"player": victim, "type": "TAKASSIZ_ACILIS", "detail": msg})
                    untraded_openings.append({"round": r_num, "player": victim, "time": round(t_ms/1000, 1)})
                    side_summary[side]["untraded_open"] += 1

                if us_alive_before > them_alive and not is_traded:
                    if victim in player_stats_summary:
                        player_stats_summary[victim]["advantage_throw_deaths"] += 1
                        player_stats_summary[victim]["by_side"][side]["adv_err"] += 1
                    msg = f"{state_before} sayı üstünlüğünde takassız ölüm ({t_ms/1000:.1f}s - {phase} | {k['weapon']})"
                    round_mistakes.append({"player": victim, "type": "USTUNLUK_HATASI", "detail": msg})

                round_deaths.append({
                    "player": victim,
                    "killer": killer,
                    "weapon": k["weapon"],
                    "time_sec": round(t_ms / 1000, 1),
                    "phase": phase,
                    "state": state_before,
                    "traded": is_traded,
                    "trader": trader,
                    "is_last_alive": is_last_alive
                })
                alive_us_set.discard(victim)
            else:
                them_alive -= 1

            us_alive_after = len(alive_us_set)

            # Clutch (1vX) tespiti
            if us_alive_after == 1 and them_alive >= 1 and clutch_player is None:
                clutch_player = next(iter(alive_us_set))
                clutch_situation = f"1v{them_alive}"

            if us_alive_after > them_alive and them_alive > 0:
                adv_states.append(f"{us_alive_after}v{them_alive}")
            elif us_alive_after < them_alive and us_alive_after > 0:
                disadv_states.append(f"{us_alive_after}v{them_alive}")

        # Round sonunda clutch ve sayı etiketlerini işle
        tags = []
        if clutch_player and clutch_player in player_stats_summary:
            ps = player_stats_summary[clutch_player]
            ps["clutch_total"] += 1
            if won_by_us:
                ps["clutch_wins"] += 1
                tags.append(f"CLUTCH KAZANILDI ({clutch_player} - {clutch_situation})")
            else:
                ps["clutch_losses"] += 1

        if not won_by_us and adv_states:
            best_adv = sorted(adv_states, key=lambda x: int(x[0]) - int(x[2]), reverse=True)[0]
            tags.append(f"SAYI ÜSTÜNLÜĞÜ KAYBI ({best_adv} → Kayıp)")
            man_adv_losses.append({"round": r_num, "peak_advantage": best_adv, "mistakes": round_mistakes})
            side_summary[side]["adv_losses"] += 1

        if won_by_us and disadv_states:
            worst_disadv = sorted(disadv_states, key=lambda x: int(x[0]) - int(x[2]))[0]
            tags.append(f"SAYI DEZAVANTAJI KAZANIMI ({worst_disadv} → Galibiyet)")
            man_disadv_wins.append({"round": r_num, "deficit": worst_disadv})
            side_summary[side]["disadv_wins"] += 1

        analyzed_rounds.append({
            "round": r_num,
            "side": side,
            "won": won_by_us,
            "tags": tags,
            "deaths": round_deaths,
            "mistakes": round_mistakes
        })

    # Clutch %W hesapla
    for p, ps in player_stats_summary.items():
        if ps["clutch_total"] > 0:
            ps["clutch_win_pct"] = round((ps["clutch_wins"] / ps["clutch_total"]) * 100, 1)

    return {
        "map_name": map_name,
        "our_team": our_team_id,
        "our_roster": list(our_roster),
        "side_summary": side_summary,
        "summary": {
            "man_adv_losses": man_adv_losses,
            "man_disadv_wins": man_disadv_wins,
            "untraded_openings": untraded_openings,
        },
        "player_stats": player_stats_summary,
        "rounds": analyzed_rounds
    }