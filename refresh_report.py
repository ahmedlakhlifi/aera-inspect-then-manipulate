"""Refresh presentation HTML without changing saved experimental evidence."""
from pathlib import Path
import json,shutil
from inspection_report import write_report
ROOT=Path(__file__).resolve().parent
run=Path((ROOT/'latest-results.txt').read_text().strip())
backup=run/'report.before-presentation.html'
if not backup.exists():shutil.copy2(run/'report.html',backup)
write_report(run,json.loads((run/'summary.json').read_text()),json.loads((run/'events.json').read_text()))
print(run/'report.html')
