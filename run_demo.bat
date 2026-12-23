@echo off
REM Forge & Filament - Snapmaker Phase 2 verification demo (Windows).
REM NOTE: this .bat mirrors run_demo.sh but was NOT executed on Windows in
REM our shop (we develop on Linux). The .sh is the verified path; the .bat
REM runs the identical four stages (A and B inline, C and D via
REM demo_check.py). Requires Python 3.10+ on PATH as "python".
setlocal
cd /d "%~dp0"
set PY=python

echo === Stage A: SliceGate mesh-gate fixture demo ===
%PY% slicegate\demo_regression.py || goto fail

echo === Stage B: Layered Relief pipeline ===
if exist .demo-work rmdir /s /q .demo-work
mkdir .demo-work
copy layered-relief\stage1_segment.py .demo-work\ >nul
copy layered-relief\stage2_extrude.py .demo-work\ >nul
pushd .demo-work
%PY% stage1_segment.py || (popd & goto fail)
%PY% stage2_extrude.py || (popd & goto fail)
popd

echo === Stages C and D: gate bodies + compare manifest ===
%PY% demo_check.py || goto fail
exit /b 0

:fail
echo DEMO RESULT: FAIL - see output above
exit /b 1
