"""Bind the locked reads to the Ice Age HUD and FN-CAM cues."""
import json
from pathlib import Path

root = Path(__file__).parent
lines = json.loads((root / 'voice_lines.json').read_text())['lines']
cues = [
    ('pointing', 'LEFT BOOT', ''), ('talking', 'ASPHALT', 'FAQ'),
    ('pointing', 'ANCIENT BISON', 'MAMMALS'), ('shocked', 'HELD FAST', 'FAQ'),
    ('deadpan', 'DIRE WOLF', 'MAMMALS'), ('shocked', 'SABER-TOOTH', 'MAMMALS'),
    ('pointing', 'WATCH THE PAW', 'MAMMALS'), ('talking', 'TRAP THEORY', 'MAMMALS'),
    ('shocked', 'FOSSIL COUNT', 'FAQ'), ('deadpan', 'YOUR CALL', ''),
    ('talking', 'NEXT: JURASSIC', ''), ('pointing', 'LEFT BOOT', '')
]
for i, (line, (pose, badge, source)) in enumerate(zip(lines, cues, strict=True), 1):
    line.update(file=f"voice/{line['name']}.wav", pose=pose, era='ICE AGE', badge=badge,
                source=f'LA BREA {source}' if source else '', depth_start=i, depth_end=i,
                segment='loop_bridge' if i == len(lines) else 'body')
(root / 'line_specs.json').write_text(json.dumps({'lines': lines}, indent=2) + '\n')
