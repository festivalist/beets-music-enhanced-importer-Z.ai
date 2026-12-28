#!/bin/bash
# Story 14.1/14.3: sample PMS cgroup CPU every 5 min for 24 h (288 samples)
CG=/sys/fs/cgroup/system.slice/plexmediaserver.service/cpu.stat
for i in $(seq 1 288); do
  TS=$(date '+%F %T')
  USAGE=$(sed -n 's/^usage_usec //p' "$CG" 2>/dev/null)
  echo "$TS $USAGE" >> /home/pi/pms-cpu.log
  sleep 300
done
