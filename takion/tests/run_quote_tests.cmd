@echo off
rem Offline quote-rule tests. Argument 1: path to vcvars64.bat. Loads nothing from Takion.
call "%~1" >nul 2>nul
if not exist "%~dp0bin" mkdir "%~dp0bin"
pushd "%~dp0bin"
cl /nologo /EHsc /W4 /Fequote_rules_test.exe "%~dp0quote_rules_test.cpp"
if errorlevel 1 (popd & exit /b 1)
"%~dp0bin\quote_rules_test.exe"
set rc=%errorlevel%
popd
exit /b %rc%
