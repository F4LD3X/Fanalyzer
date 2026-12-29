import unittest

from app.analyzer import parse_and_analyze_match

US = ["u1", "u2", "u3", "u4", "u5"]
THEM = ["t1", "t2", "t3", "t4", "t5"]


def analyze(kills, won=False, plant=None, defuse=None):
    """kills: (saniye, katil, kurban, silah, canlandırılanlar) listesinden tek roundluk maç kurar."""
    segments = [
        {"type": "player-summary", "attributes": {"platformUserIdentifier": p},
         "metadata": {"teamId": team, "agentName": "Jett"}, "stats": {}}
        for team, roster in (("A", US), ("B", THEM)) for p in roster
    ]
    segments += [
        {"type": "player-round", "attributes": {"round": 1, "platformUserIdentifier": p},
         "metadata": {"teamId": team, "teamSide": "attacker" if team == "A" else "defender",
                      "hasWon": (team == "A") == won}}
        for team, roster in (("A", US), ("B", THEM)) for p in roster
    ]
    segments.append({"type": "round-summary", "attributes": {"round": 1}, "metadata": {
        "plant": {"roundTime": plant * 1000} if plant else None,
        "defuse": {"roundTime": defuse * 1000} if defuse else None,
    }})
    alive = set(US + THEM)
    for time, killer, victim, *rest in kills:
        weapon = rest[0] if rest else "Vandal"
        alive |= set(rest[1]) if len(rest) > 1 else set()
        alive.discard(victim)
        segments.append({
            "type": "player-round-kills",
            "attributes": {"round": 1, "platformUserIdentifier": killer, "opponentPlatformUserIdentifier": victim},
            "metadata": {"roundTime": time * 1000, "weaponName": weapon,
                         "playerLocations": [{"platformUserIdentifier": p} for p in alive]},
        })
    return parse_and_analyze_match({"data": {"metadata": {}, "segments": segments}}, team_id="A")


class SpikeDeaths(unittest.TestCase):
    def test_explosion_is_not_a_mistake_or_clutch(self):
        for weapon in ("Bomb", "Spike"):
            kills = [(20 + i, "u1", t) for i, t in enumerate(THEM[:4])]
            kills += [(30 + i, "t5", u) for i, u in enumerate(["u1", "u2", "u3"])]
            r = analyze(kills + [(75, "u4", "u4", weapon)], won=True, plant=30)
            u4 = r["player_stats"]["u4"]
            self.assertEqual(u4["total_deaths"], 1)
            self.assertEqual(u4["untraded_deaths"], 0)
            self.assertEqual(u4["advantage_throw_deaths"], 0)
            self.assertEqual(sum(p["clutch_total"] for p in r["player_stats"].values()), 0)
            self.assertTrue(r["rounds"][0]["deaths"][-1]["after_round"])

    def test_kill_after_defuse_is_ignored(self):
        r = analyze([(50, "t1", "u1")], plant=20, defuse=45)
        self.assertEqual(r["player_stats"]["u1"]["untraded_deaths"], 0)

    def test_self_kill_is_not_an_opening(self):
        r = analyze([(5, "u1", "u1", "Showstopper"), (10, "u2", "t1")])
        self.assertEqual(r["player_stats"]["u1"]["fk"], 0)
        self.assertEqual(r["player_stats"]["u1"]["fd"], 0)
        self.assertEqual(r["player_stats"]["u2"]["fk"], 1)


class Revives(unittest.TestCase):
    def test_revived_enemy_counts_as_alive(self):
        r = analyze([(10, "u1", "t1"), (30, "t2", "u2", "Vandal", ["t1"])])
        death = r["rounds"][0]["deaths"][0]
        self.assertEqual(death["state"], "5v5")
        self.assertEqual(r["player_stats"]["u2"]["advantage_throw_deaths"], 0)

    def test_revived_teammate_dying_twice(self):
        r = analyze([(10, "t1", "u1"), (30, "t1", "u2", "Vandal", ["u1"]), (40, "t1", "u1")])
        self.assertEqual([d["state"] for d in r["rounds"][0]["deaths"]], ["5v5", "5v5", "4v5"])

    def test_revived_teammate_cancels_clutch(self):
        kills = [(10 + i, "t1", u) for i, u in enumerate(US[:4])]
        r = analyze(kills + [(40, "u5", "t1", "Vandal", ["u1"])], won=True)
        self.assertEqual(r["player_stats"]["u5"]["clutch_total"], 0)


class NormalRounds(unittest.TestCase):
    def test_trade_opening_and_clutch(self):
        kills = [(10, "t1", "u1"), (13, "u2", "t1"), (30, "t2", "u2"), (40, "t2", "u3"), (50, "t2", "u4")]
        r = analyze(kills, won=True)
        stats = r["player_stats"]
        self.assertEqual((stats["u1"]["fd"], stats["u1"]["traded_deaths"]), (1, 1))
        self.assertEqual(stats["u2"]["untraded_deaths"], 1)
        self.assertEqual((stats["u5"]["clutch_wins"], stats["u5"]["clutch_total"]), (1, 1))

    def test_untraded_death_in_advantage(self):
        r = analyze([(10, "u1", "t1"), (30, "t2", "u2")])
        self.assertEqual(r["player_stats"]["u2"]["advantage_throw_deaths"], 1)


if __name__ == "__main__":
    unittest.main()
