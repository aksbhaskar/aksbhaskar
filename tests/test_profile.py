import io
import json
import os
from unittest import TestCase
from unittest.mock import call, patch

from scripts import profile


class TileCounts(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GITHUB_TOKEN="fixture"))
        self.enterContext(patch.dict(profile.CONF, tiles=12, hide_tiles=[], spotlight=[]))
        self.enterContext(patch.object(profile, "org_id", return_value=1))
        self.enterContext(patch.object(profile, "logo", return_value=None))
        self.enterContext(patch.object(profile, "svg"))
        self.post = self.enterContext(patch("urllib.request.urlopen"))
        self.rest = self.enterContext(patch.object(profile, "get", return_value={"stargazers_count": 7}))

    def test_highest_count_can_arrive_in_the_second_batch(self):
        groups = [(f"org/project{i}", [1]) for i in range(36)]
        replies = []
        for start in (0, 25):
            data = {f"r{i}": {"nameWithOwner": repo, "stargazerCount": start + i}
                    for i, (repo, _) in enumerate(groups[start:start + 25])}
            replies.append(io.BytesIO(json.dumps({"data": data}).encode()))
        self.post.side_effect = replies
        first_row = profile.tiles(groups)[0]
        self.assertIn("org/project35: 35 stars", first_row)
        self.assertEqual([c.args[0].data.count(b"repository(") for c in self.post.call_args_list], [25, 11])
        self.rest.assert_not_called()

    def test_partial_result_preserves_zero_and_rechecks_uncertain_counts(self):
        response = {
            "data": {
                "r0": {"nameWithOwner": "org/a", "stargazerCount": 0},
                "r1": {"nameWithOwner": "new/b", "stargazerCount": 8},
                "r2": {"nameWithOwner": "org/c", "stargazerCount": 9},
                "r3": {"nameWithOwner": "org/d", "stargazerCount": True},
            },
            "errors": [{"path": ["r2", "stargazerCount"]}],
        }
        self.post.return_value = io.BytesIO(json.dumps(response).encode())
        tiles = "".join(profile.tiles([(f"org/{name}", [1]) for name in "abcde"]))
        self.assertEqual(self.rest.call_args_list, [call(f"/repos/org/{name}") for name in "bcde"])
        self.assertIn("org/a: 0 stars", tiles)
        self.assertLess(tiles.index("org/e"), tiles.index("org/b"))
        self.assertLess(tiles.index("org/b"), tiles.index("org/a"))

    def test_unavailable_endpoint_falls_back_for_the_whole_refresh(self):
        self.post.side_effect = TimeoutError
        groups = [(f"org/project{i}", [1]) for i in range(51)]
        profile.tiles(groups)
        self.post.assert_called_once()
        self.assertEqual(self.rest.call_args_list, [call(f"/repos/{repo}") for repo, _ in groups])

    def test_no_token_or_single_project_keeps_the_existing_rest_path(self):
        groups = [("org/a", [1]), ("org/b", [2])]
        self.post.return_value = io.BytesIO(b"{}")
        profile.tiles(groups[:1])
        del os.environ["GITHUB_TOKEN"]
        profile.tiles(groups)
        self.post.assert_not_called()
        self.assertEqual(self.rest.call_args_list, [call("/repos/org/a"), call("/repos/org/a"), call("/repos/org/b")])
