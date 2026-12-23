#!/bin/bash
cd /workspace/btr
if [ -f /tmp/btr.pid ]; then kill "$(cat /tmp/btr.pid)" 2>/dev/null; sleep 1; fi
STYLEGUIDE=1 ADMIN_PASSWORD=Riff2026pass setsid nohup python3 app.py > /tmp/app.log 2>&1 < /dev/null &
echo $! > /tmp/btr.pid
