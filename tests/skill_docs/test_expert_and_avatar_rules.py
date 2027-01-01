from __future__ import annotations

import io
import json
import random
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tests.skill_docs._fixtures import (
    REPO_ROOT,
    codes_of,
    copy_template,
    read_plugin,
    read_settings,
    write_plugin,
    write_settings,
)
from tools.package_validator.api import validate_expert
from tools.package_validator.avatars import generate_all_avatars

MAKER = "hetun-shopcard-maker"
TEAM = "hetun-shopcard-team"
LEAD_ID = "hetun-shopcard-team-lead"
COPY_ID = "hetun-shopcard-copywriter"
COMP_ID = "hetun-shopcard-compliance"
VIS_ID = "hetun-shopcard-visual"


class CommittedExpertMetadataTests(unittest.TestCase):
    def test_committed_plugin_json_and_avatar_contracts(self) -> None:
        for pkg_name in (MAKER, TEAM):
            with self.subTest(package=pkg_name):
                src = REPO_ROOT / "experts" / pkg_name
                self.assertFalse((src / ".codebuddy-plugin").exists(), "source must not commit .codebuddy-plugin")
                self.assertFalse((src / "skills").exists(), "source intentionally omits embedded skills/")
                plugin = read_plugin(src)
                self.assertEqual(plugin["author"], {"name": "hetun925"})
                self.assertNotIn("email", plugin["author"])
                self.assertEqual(plugin["name"], pkg_name)
                self.assertEqual(plugin["plugin"], pkg_name)
                self.assertEqual(plugin["categoryId"], "07-SalesCommerce")
                self.assertEqual(plugin["license"], "MIT")
                self.assertEqual(plugin["homepage"], "https://github.com/hetun925/shopcard-forge")
                self.assertEqual(len(plugin["displayDescription"]["zh"]), 45 if pkg_name == MAKER else 44)
                self.assertTrue(40 <= len(plugin["displayDescription"]["zh"]) <= 50)
                self.assertTrue(plugin["displayDescription"]["en"].strip())
                self.assertEqual(len(plugin["tags"]), 3)
                self.assertEqual(len(plugin["quickPrompts"]), 3)
                self.assertEqual(plugin["defaultInitPrompt"], plugin["quickPrompts"][0])
                self.assertEqual(plugin["skills"], ["./skills/hetun-shopcard-forge"])

                avatar_paths = [plugin["avatar"]]
                if plugin["expertType"] == "team":
                    self.assertEqual(plugin["profession"], plugin["displayName"])
                    self.assertEqual(plugin["displayName"]["zh"], "电商主图专家团")
                    self.assertEqual(plugin["profession"], plugin["displayName"])
                    self.assertEqual(plugin["agentName"], LEAD_ID)
                    self.assertEqual(plugin["teamInfo"]["leadAgent"], LEAD_ID)
                    self.assertEqual(plugin["teamInfo"]["memberAgents"], [COPY_ID, COMP_ID, VIS_ID])
                    self.assertEqual([m["id"] for m in plugin["members"]], [LEAD_ID, COPY_ID, COMP_ID, VIS_ID])
                    self.assertEqual(read_settings(src), {"agent": LEAD_ID})
                    self.assertEqual(len({m["avatar"] for m in plugin["members"]} | {plugin["avatar"]}), 5)
                    avatar_paths.extend(m["avatar"] for m in plugin["members"])
                else:
                    self.assertEqual(plugin["agentName"], MAKER)
                    self.assertEqual(plugin["displayName"]["zh"], "电商主图制作")

                for rel in avatar_paths:
                    p = src / rel
                    self.assertTrue(p.is_file(), rel)
                    self.assertLessEqual(p.stat().st_size, 512000)
                    with Image.open(p) as img:
                        self.assertEqual(img.format, "PNG")
                        self.assertEqual(img.size, (512, 512))

    def test_unassembled_source_expert_fails_validation(self) -> None:
        for pkg_name in (MAKER, TEAM):
            r = validate_expert(REPO_ROOT / "experts" / pkg_name)
            self.assertFalse(r.valid, f"unassembled {pkg_name} must not pass validation")
            self.assertIn("EXPERT_SKILL_MISSING", codes_of(r))

    def test_avatar_generator_writes_deterministic_valid_pngs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths1 = generate_all_avatars(root)
            self.assertEqual(len(paths1), 6)
            snaps1 = [p.read_bytes() for p in paths1]
            paths2 = generate_all_avatars(root)
            snaps2 = [p.read_bytes() for p in paths2]
            self.assertEqual(snaps1, snaps2)
            for p in paths1:
                self.assertLess(p.stat().st_size, 512000)
                with Image.open(p) as img:
                    self.assertEqual(img.format, "PNG")
                    self.assertEqual(img.size, (512, 512))


class AssembledExpertPositiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)

    def test_both_assembled_templates_pass_validate_expert(self) -> None:
        for name in (MAKER, TEAM):
            parent = self.tmp / f"{name}-parent"
            parent.mkdir()
            pkg = copy_template(name, parent)
            report = validate_expert(pkg)
            self.assertTrue(report.valid, [(f.code, f.path, f.message) for f in report.errors])


class SoloAndTeamMutationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)
        self._counter = 0

    def _copy(self, name: str) -> Path:
        self._counter += 1
        parent = self.tmp / f"case-{self._counter}"
        parent.mkdir()
        return copy_template(name, parent)

    def _assert_invalid_with(self, pkg: Path, code: str | None = None) -> None:
        report = validate_expert(pkg)
        self.assertFalse(report.valid, f"expected invalid, got valid report for {pkg.name}")
        if code is not None:
            self.assertIn(code, codes_of(report), [(f.code, f.path, f.message) for f in report.errors])
        for f in report.errors + report.warnings:
            self.assertFalse(f.path.startswith("/"))
            self.assertNotIn(str(self.tmp), f.path)
        serialized = json.dumps(report.to_dict(), ensure_ascii=False)
        self.assertNotIn(str(self.tmp), serialized)

    def test_display_description_zh_exact_39_40_50_51(self) -> None:
        for pkg_name in (MAKER, TEAM):
            for n in (39, 40, 50, 51):
                with self.subTest(package=pkg_name, length=n):
                    pkg = self._copy(pkg_name)
                    plugin = read_plugin(pkg)
                    plugin["displayDescription"]["zh"] = "文" * n
                    write_plugin(pkg, plugin)
                    report = validate_expert(pkg)
                    if n in (40, 50):
                        self.assertTrue(report.valid, [(f.code, f.message) for f in report.errors])
                    else:
                        self.assertFalse(report.valid)
                        self.assertIn("DISPLAY_DESCRIPTION_LENGTH", codes_of(report))

    def test_tags_and_quick_prompts_and_default_prompt(self) -> None:
        for count in (2, 4):
            pkg = self._copy(TEAM)
            plugin = read_plugin(pkg)
            base = plugin["tags"][0]
            plugin["tags"] = [dict(base) for _ in range(count)]
            write_plugin(pkg, plugin)
            self._assert_invalid_with(pkg, "TAGS_INVALID")

        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["tags"][0] = {"en": "Only English", "zh2": "坏"}
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TAGS_INVALID")

        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["tags"][1]["zh"] = plugin["tags"][0]["zh"]
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TAGS_INVALID")

        for count in (2, 4):
            pkg = self._copy(MAKER)
            plugin = read_plugin(pkg)
            base = plugin["quickPrompts"][0]
            plugin["quickPrompts"] = [dict(base) for _ in range(count)]
            write_plugin(pkg, plugin)
            self._assert_invalid_with(pkg, "QUICK_PROMPTS_INVALID")

        for lang_key in ("zh", "en"):
            pkg = self._copy(TEAM)
            plugin = read_plugin(pkg)
            plugin["defaultInitPrompt"][lang_key] = plugin["defaultInitPrompt"][lang_key] + " (changed)"
            write_plugin(pkg, plugin)
            self._assert_invalid_with(pkg, "DEFAULT_PROMPT_MISMATCH")

        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["quickPrompts"][0]["en"] = plugin["quickPrompts"][0]["en"] + "!"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "DEFAULT_PROMPT_MISMATCH")

    def test_avatar_dimensions_size_format_missing_and_bad_path(self) -> None:
        for w, h in ((511, 512), (512, 511)):
            pkg = self._copy(MAKER)
            Image.new("RGB", (w, h), (10, 80, 120)).save(pkg / "avatars" / "expert.png", format="PNG")
            self._assert_invalid_with(pkg, "AVATAR_SIZE_INVALID")

        pkg = self._copy(MAKER)
        noise = random.Random(7).randbytes(512 * 512 * 3)
        noise_path = pkg / "avatars" / "expert.png"
        Image.frombytes("RGB", (512, 512), noise).save(noise_path, format="PNG")
        self.assertGreater(noise_path.stat().st_size, 512000, "random RGB PNG should exceed 512000 bytes")
        self._assert_invalid_with(pkg, "AVATAR_TOO_LARGE")

        pkg = self._copy(TEAM)
        buf = io.BytesIO()
        Image.new("RGB", (512, 512), (120, 40, 60)).save(buf, format="JPEG", quality=90)
        target = pkg / "avatars" / "team.png"
        target.write_bytes(buf.getvalue())
        self._assert_invalid_with(pkg, "AVATAR_FORMAT_INVALID")

        pkg = self._copy(MAKER)
        (pkg / "avatars" / "expert.png").unlink()
        self._assert_invalid_with(pkg, "AVATAR_NOT_FOUND")

        pkg = self._copy(MAKER)
        plugin = read_plugin(pkg)
        plugin["avatar"] = "../escape.png"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "AVATAR_PATH_INVALID")

    def test_team_double_alignment_and_lead_settings_rules(self) -> None:
        # memberAgents includes lead
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["teamInfo"]["memberAgents"].append(LEAD_ID)
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TEAM_LEAD_IN_MEMBER_AGENTS")

        # delete lead from members
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["members"] = [m for m in plugin["members"] if m["role"] != "lead"]
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TEAM_LEAD_COUNT_INVALID")

        # two leads
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["members"][1]["role"] = "lead"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TEAM_LEAD_COUNT_INVALID")

        # non-lead count mismatches memberAgents (one member missing from members)
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["members"] = [m for m in plugin["members"] if m["id"] != VIS_ID]
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TEAM_MEMBER_AGENTS_MISMATCH")

        # memberAgents duplicate ID
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["teamInfo"]["memberAgents"] = [COPY_ID, COMP_ID, COPY_ID]
        write_plugin(pkg, plugin)
        report = validate_expert(pkg)
        self.assertFalse(report.valid)
        self.assertTrue({"TEAM_MEMBER_AGENTS_DUPLICATE", "TEAM_MEMBER_AGENTS_MISMATCH"} & codes_of(report))

        # memberAgents has an extra unlisted ID while keeping real ones
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["teamInfo"]["memberAgents"].append("hetun-shopcard-unlisted")
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "TEAM_MEMBER_AGENTS_MISMATCH")

        # settings.json agent mismatch
        pkg = self._copy(TEAM)
        write_settings(pkg, {"agent": "hetun-other-lead"})
        self._assert_invalid_with(pkg, "SETTINGS_MISMATCH")

        # settings.json extra key rejected
        pkg = self._copy(TEAM)
        sdata = read_settings(pkg)
        sdata["extra"] = True
        write_settings(pkg, sdata)
        self._assert_invalid_with(pkg, "SETTINGS_MISMATCH")

        # team profession.zh / profession.en mismatch with displayName
        for lang_key in ("zh", "en"):
            pkg = self._copy(TEAM)
            plugin = read_plugin(pkg)
            plugin["profession"][lang_key] = plugin["profession"][lang_key] + "x"
            write_plugin(pkg, plugin)
            self._assert_invalid_with(pkg, "TEAM_PROFESSION_MISMATCH")

        # two members sharing avatar path
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["members"][3]["avatar"] = plugin["members"][1]["avatar"]
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "AVATAR_DUPLICATE_PATH")

        # member displayName differs from MD frontmatter
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["members"][1]["displayName"]["zh"] = "别的名字"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "MEMBER_PROFILE_MISMATCH")

        # bare team-lead agentName rejected
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["agentName"] = "team-lead"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "PLUGIN_AGENT_NAME_INVALID")

    def test_four_way_naming_and_agent_frontmatter_rules(self) -> None:
        pkg = self._copy(TEAM)
        plugin = read_plugin(pkg)
        plugin["plugin"] = "hetun-not-equal"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "NAME_4WAY_MISMATCH")

        # directory name differs from plugin.name
        parent = self.tmp / "renamed-dir-parent"
        parent.mkdir()
        renamed = copy_template(MAKER, parent, dir_name="hetun-wrong-dir")
        self._assert_invalid_with(renamed, "NAME_4WAY_MISMATCH")

        # MD frontmatter name differs from file stem (non-lead member)
        pkg = self._copy(TEAM)
        md_path = pkg / "agents" / f"{COPY_ID}.md"
        text = md_path.read_text(encoding="utf-8")
        self.assertIn(f'name: "{COPY_ID}"', text)
        md_path.write_bytes(text.replace(f'name: "{COPY_ID}"', 'name: "wrong-name"', 1).encode("utf-8"))
        self._assert_invalid_with(pkg, "AGENT_NAME_MISMATCH")

        # Main agent MD frontmatter name mismatch also trips NAME_4WAY_MISMATCH
        pkg = self._copy(TEAM)
        main_md = pkg / "agents" / f"{LEAD_ID}.md"
        mtext = main_md.read_text(encoding="utf-8").replace(f'name: "{LEAD_ID}"', 'name: "other-lead"', 1)
        main_md.write_bytes(mtext.encode("utf-8"))
        self._assert_invalid_with(pkg, "NAME_4WAY_MISMATCH")

        # tools key forbidden in frontmatter
        pkg = self._copy(MAKER)
        md_path = pkg / "agents" / f"{MAKER}.md"
        text = md_path.read_text(encoding="utf-8")
        md_path.write_bytes(text.replace("maxTurns: 80\n", 'maxTurns: 80\ntools: "Bash"\n', 1).encode("utf-8"))
        self._assert_invalid_with(pkg, "AGENT_TOOLS_FORBIDDEN")

        # maxTurns wrong value for role
        pkg = self._copy(TEAM)
        md_path = pkg / "agents" / f"{COPY_ID}.md"
        text = md_path.read_text(encoding="utf-8").replace("maxTurns: 50", "maxTurns: 160", 1)
        md_path.write_bytes(text.encode("utf-8"))
        self._assert_invalid_with(pkg, "AGENT_MAX_TURNS_INVALID")

        # deleting a member MD breaks three-way stem alignment
        pkg = self._copy(TEAM)
        (pkg / "agents" / f"{VIS_ID}.md").unlink()
        self._assert_invalid_with(pkg, "AGENT_FILES_MISMATCH")

        # removing embedded skill SKILL.md fails even if everything else intact
        pkg = self._copy(MAKER)
        (pkg / "skills" / "hetun-shopcard-forge" / "SKILL.md").unlink()
        self._assert_invalid_with(pkg, "EXPERT_SKILL_MISSING")

        # invalid categoryId / email in author
        pkg = self._copy(MAKER)
        plugin = read_plugin(pkg)
        plugin["categoryId"] = "99-Invalid"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "PLUGIN_CATEGORY_INVALID")

        pkg = self._copy(MAKER)
        plugin = read_plugin(pkg)
        plugin["author"]["email"] = "author" + chr(64) + "mail" + "." + "test"
        write_plugin(pkg, plugin)
        self._assert_invalid_with(pkg, "PLUGIN_AUTHOR_INVALID")

        # Protocol token removed from lead prompt
        pkg = self._copy(TEAM)
        main_md = pkg / "agents" / f"{LEAD_ID}.md"
        text = main_md.read_text(encoding="utf-8").replace("TeamCreate", "CreateATeam")
        main_md.write_bytes(text.encode("utf-8"))
        self._assert_invalid_with(pkg, "LEAD_PROTOCOL_MISSING")

        # Member prompt missing SendMessage token
        pkg = self._copy(TEAM)
        member_md = pkg / "agents" / f"{COMP_ID}.md"
        text = member_md.read_text(encoding="utf-8").replace("SendMessage", "SendMsg")
        member_md.write_bytes(text.encode("utf-8"))
        self._assert_invalid_with(pkg, "MEMBER_PROTOCOL_MISSING")

    def test_codebuddy_mirror_compatibility(self) -> None:
        pkg = self._copy(MAKER)
        wb_bytes = (pkg / ".workbuddy-plugin" / "plugin.json").read_bytes()
        cb_dir = pkg / ".codebuddy-plugin"
        cb_dir.mkdir()
        (cb_dir / "plugin.json").write_bytes(wb_bytes)
        r_ok = validate_expert(pkg)
        self.assertTrue(r_ok.valid, [(f.code, f.message) for f in r_ok.errors])

        (cb_dir / "plugin.json").write_bytes(wb_bytes.replace(b'"0.1.0"', b'"0.2.0"', 1))
        r_bad = validate_expert(pkg)
        self.assertFalse(r_bad.valid)
        self.assertIn("CODEBUDDY_PLUGIN_MISMATCH", codes_of(r_bad))


if __name__ == "__main__":
    unittest.main()
