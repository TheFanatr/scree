param([Parameter(Mandatory=$true)][ValidatePattern("^[A-F0-9]{64}$")][string]$ExpectedSha)
$ErrorActionPreference='Stop'
$r=$PSScriptRoot;$exe="$r\build-output-sdk\iShareScreen-native.exe";$out="$r\compiled-acceptance"
if((Get-Content "$r\build-sdk-exit.txt" -Raw).Trim() -ne '0'){throw 'build incomplete'}
if((Get-Content -LiteralPath "$r\wrapper-exit.txt" -Raw).Trim()-ne'0'){throw 'wrapper incomplete'}
if((Get-FileHash -LiteralPath "$r\input-manifest.json").Hash-ne'18F0EDEA539F1A3DEE07FF72E22F103BEB8CCF172D6FD1DF1F0EBAFF236F4514'){throw 'manifest mismatch'}
$i=Get-Content "$r\input-manifest.json" -Raw|ConvertFrom-Json
foreach($f in $i){$p=Join-Path $r $f.relative;if((Get-FileHash -LiteralPath $p).Hash-ne$f.sha-or(Get-Item -LiteralPath $p).Length-ne$f.size){throw "source or tool input mismatch $($f.relative)"}}
$sha=(Get-FileHash -LiteralPath $exe).Hash
if($sha-ne$ExpectedSha){throw 'exact compiler artifact mismatch'}
if((Get-Content -LiteralPath "$r\combined.exit" -Raw).Trim()-ne'0'-or(Get-FileHash -LiteralPath "$r\combined.stdout").Hash-ne'8D89F1EEE1423D5AA2DB85C367597081C4C00DFFEDEFFA2563EC9E98D9112702'){throw 'combined source test mismatch'}
if(Test-Path -LiteralPath $out){throw 'acceptance output exists'}
New-Item -ItemType Directory -Path $out|Out-Null
@{sha=$sha;size=(Get-Item -LiteralPath $exe).Length;generatedOnly=$true}|ConvertTo-Json|Set-Content "$out\pin.json"
$tests=@(
 @{name='workspace';args=@('--generated-local-presentation-workspaces-test');expected=0},
 @{name='health';args=@('--generated-local-ui-health');expected=0},
 @{name='packaging';args=@('--packaging-self-test');expected=0},
 @{name='mixed';args=@('--generated-local-presentation-workspaces-test','--host','unused.invalid');expected=2},
 @{name='help';args=@('--host','unused.invalid','--help');expected=0},
 @{name='unsupported';args=@('--host','unused.invalid','--frontend','browser','--local-view-workspace');expected=2}
)
foreach($t in $tests){
 $d=Join-Path $out $t.name;New-Item -ItemType Directory -Path $d|Out-Null
 if((Get-FileHash -LiteralPath $exe).Hash-ne$sha){throw 'exe pin changed'}
 $proc=Start-Process -FilePath $exe -ArgumentList $t.args -WorkingDirectory $d -WindowStyle Hidden -PassThru -RedirectStandardOutput "$d\stdout.txt" -RedirectStandardError "$d\stderr.txt"
 @{args=$t.args;expected=$t.expected;sha=$sha;pid=$proc.Id}|ConvertTo-Json|Set-Content "$d\dispatch.json"
 if(!$proc.WaitForExit(90000)){$proc.Kill();$proc.WaitForExit();'timeout'|Set-Content "$d\exit.txt";throw "timeout $($t.name)"}
 $proc.ExitCode|Set-Content "$d\exit.txt";if($proc.ExitCode-ne$t.expected){throw "failed $($t.name): $($proc.ExitCode)"};Write-Output "PASS $($t.name)"
}
$w=Get-Content "$out\workspace\stdout.txt" -Raw|ConvertFrom-Json
if(!$w.actual_local_view_reopen -or $w.reopen_present_count -lt 16 -or !$w.actual_frame_component -or !$w.actual_view_scope -or !$w.no_remote -or $w.actual_gpu_presents -lt 14){throw 'missing frame component evidence'}
if(!(Select-String -LiteralPath "$out\help\stdout.txt" -SimpleMatch '--local-view-workspace')){throw 'missing opt-in flag'}
if(!(Select-String -LiteralPath "$out\unsupported\stderr.txt" -SimpleMatch 'requires the Windows interactive desktop viewer')){throw 'missing rejection reason'}
@{pass=$true;tests=$tests.Count;frameComponent=$w;sha=$sha;generatedOnly=$true;localViewOption=$true;wrongModeRejected=$true;combinedSourceReceipt=(Get-FileHash -LiteralPath "$r\combined.stdout").Hash;manifest=(Get-FileHash -LiteralPath "$r\input-manifest.json").Hash}|ConvertTo-Json -Depth 10|Set-Content "$out\terminal.json"

