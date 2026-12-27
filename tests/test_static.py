from pathlib import Path
import re
root=Path(__file__).parents[1]
worker=(root/'worker/index.js').read_text()
admin=(root/'site/admin.js').read_text()
public=(root/'site/suggest.js').read_text()
assert 'OWNER_GITHUB_ID' in worker
assert 'verifyTurnstile' in worker
assert "if(!(await check(req,e)))" in worker
assert "path='assets/conference-images/'" in worker
assert 'data/conferences.json' in worker
assert 'scope:\'read:user\'' in worker
assert 'sessionStorage' in admin
assert "issue_number" in admin
assert 'turnstile' in public
assert len([x for x in (root/'site').glob('*')])>=7
print('Static checks: 9 passed')
