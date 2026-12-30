"""Print exact test counts from a pytest JUnit XML file."""
import os
import sys
import xml.etree.ElementTree as ET

cases = list(ET.parse(sys.argv[1]).getroot().iter("testcase"))
failed = [c for c in cases if c.find("failure") is not None or c.find("error") is not None]
skipped = [c for c in cases if c.find("skipped") is not None]
line = (f"passed={len(cases) - len(failed) - len(skipped)} failed={len(failed)} "
        f"skipped={len(skipped)} total={len(cases)}")
details = [f"SKIPPED {c.get('classname')}::{c.get('name')}: {c.find('skipped').get('message')}" for c in skipped]
details += [f"FAILED {c.get('classname')}::{c.get('name')}" for c in failed]
text = "\n".join([line, *details])
print(text)
if os.getenv("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write("### pytest\n```\n" + text + "\n```\n")
if "--require-no-skips" in sys.argv and (skipped or not cases):
    sys.exit("Tests were skipped: a required tool is missing on this runner")
