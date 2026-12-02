#!/bin/sh
# Full evaluation, one command. Order matters only for time: the core run first, then the feature runs.
# Every step resumes if interrupted; add --retry-errors to a step to redo runs that failed from API errors.
set -e
python load_hands.py
python run_eval.py --set test --run-id final
python report.py --run-id final
python run_eval.py --set faults --systems agent,agent_noplan --run-id f4-faults --no-repeats
python report.py --run-id f4-faults
python reuse_runs.py --from final --to f7-fast --system agent
python run_eval.py --set test --systems agent,agent_fast --run-id f7-fast --no-repeats
python report.py --run-id f7-fast --pairs agent_fast:agent
python run_attacks.py
python report_attacks.py
A=${GEMINI_MODEL:-gemini-3.5-flash}
B=${F5_MODEL_B:-gemini-3.5-flash-lite}
python mcp_checks.py
for d in v1 v2; do
  python run_eval.py --set test --systems agent_mcp --run-id f5-a-$d --model $A --mcp-desc $d --no-repeats
  python run_eval.py --set test --systems agent_mcp --run-id f5-b-$d --model $B --mcp-desc $d --no-repeats
done
python report_mcp.py
python regrade.py --run-id final --run-id f5-a-v1 --run-id f5-b-v1 --run-id f5-a-v2 --run-id f5-b-v2
python report.py --run-id final
python report_mcp.py
