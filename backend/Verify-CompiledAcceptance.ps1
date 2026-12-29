$ErrorActionPreference='Stop'
$r=$PSScriptRoot
$exe="$r\build-output-sdk\iShareScreen-native.exe";$out="$r\compiled-acceptance"
$sha='F06C1F037BDEEA5637CB212D4EC797B8C1564F4BC94DB6942906BFBBEA410170'
if((Get-FileHash -LiteralPath $exe).Hash-ne$sha-or(Get-Content -LiteralPath "$r\build-sdk-exit.txt" -Raw).Trim()-ne'0'-or(Get-Content -LiteralPath "$r\wrapper-exit.txt" -Raw).Trim()-ne'0'){throw 'compiler identity'}
if(Test-Path -LiteralPath "$out\terminal.json"){throw 'existing terminal'}
if((Get-FileHash -LiteralPath "$r\input-manifest.json").Hash-ne'18F0EDEA539F1A3DEE07FF72E22F103BEB8CCF172D6FD1DF1F0EBAFF236F4514'){throw 'manifest mismatch'}
$m=Get-Content -LiteralPath "$r\input-manifest.json" -Raw|ConvertFrom-Json;foreach($f in $m){$p=Join-Path $r $f.relative;if((Get-FileHash -LiteralPath $p).Hash-ne$f.sha-or(Get-Item -LiteralPath $p).Length-ne$f.size){throw 'input mismatch'}}
if((Get-Content -LiteralPath "$r\native-acceptance.exit" -Raw).Trim()-ne'1'-or!(Select-String -LiteralPath "$r\native-acceptance.log" -SimpleMatch 'missing frame component evidence')){throw 'original rejection missing'}
$tests=@(
 @{name='workspace';args=@('--generated-local-presentation-workspaces-test');expected=0},
 @{name='health';args=@('--generated-local-ui-health');expected=0},
 @{name='packaging';args=@('--packaging-self-test');expected=0},
 @{name='mixed';args=@('--generated-local-presentation-workspaces-test','--host','unused.invalid');expected=2},
 @{name='help';args=@('--host','unused.invalid','--help');expected=0},
 @{name='unsupported';args=@('--host','unused.invalid','--frontend','browser','--local-view-workspace');expected=2})
foreach($t in $tests){$d=Join-Path $out $t.name;$a=Get-Content -LiteralPath "$d\dispatch.json" -Raw|ConvertFrom-Json;if($a.sha-ne$sha-or$a.expected-ne$t.expected-or(($a.args-join' ')-ne($t.args-join' '))-or[int](Get-Content -LiteralPath "$d\exit.txt" -Raw)-ne$t.expected){throw "test mismatch $($t.name)"}}
$w=Get-Content -LiteralPath "$out\workspace\stdout.txt" -Raw|ConvertFrom-Json
foreach($k in 'actual_local_view_reopen','actual_entry_generated','native_local_controls','native_button_scoped_selection','retained_renderer','empty_recovery','actual_frame_component','actual_view_scope','no_remote'){if(!$w.$k){throw "missing frame evidence $k"}}
if($w.reopen_present_count-ne15-or$w.actual_gpu_presents-ne14){throw 'unexpected present count'}
$traces=@{}
foreach($name in 'parent','successor'){$d=Join-Path "$r\redraw-delta" $name;if((Get-Content -LiteralPath "$d\exit.txt" -Raw).Trim()-ne'0'){throw 'source trace failed'};$lines=Get-Content -LiteralPath "$d\stdout.txt";if($lines.Count-ne2){throw 'trace format'};$traces[$name]=@{case=($lines[0]|ConvertFrom-Json);trace=($lines[1]|ConvertFrom-Json)}}
$p=$traces.parent;$n=$traces.successor
if($p.case.reopen_present_count-ne16-or$n.case.reopen_present_count-ne15-or$p.trace.total_paints-ne30-or$n.trace.total_paints-ne29-or$p.trace.active_paints-ne24-or$n.trace.active_paints-ne24-or$p.trace.blank_update_paints-ne1-or$n.trace.blank_update_paints-ne0){throw 'redraw delta mismatch'}
$trim=@($p.trace.trace|Where-Object {!($_.active-eq$null-and$_.caller-eq'update'-and$_.module-eq'desktop_workspace_binding.py')})
if(($trim|ConvertTo-Json -Depth 5 -Compress)-ne($n.trace.trace|ConvertTo-Json -Depth 5 -Compress)){throw 'other paint trace changed'}
foreach($field in $w.PSObject.Properties.Name){if(($w.$field|ConvertTo-Json -Compress)-ne($n.case.$field|ConvertTo-Json -Compress)){throw "source and compiled mismatch $field"}}
foreach($size in '830x550','480x670'){if(@(Select-String -LiteralPath "$out\health\stdout.txt" -SimpleMatch "PASS $size, own native caption exact").Count-ne3){throw 'native health title evidence'}}
if(!(Select-String -LiteralPath "$out\help\stdout.txt" -SimpleMatch '--local-view-workspace')-or!(Select-String -LiteralPath "$out\unsupported\stderr.txt" -SimpleMatch 'requires the Windows interactive desktop viewer')){throw 'CLI acceptance'}
$package=Get-Content -LiteralPath "$out\packaging\stdout.txt" -Raw|ConvertFrom-Json
if(!$package.compiled-or !$package.child_cli_help-or !$package.native_dependencies_imported-or !$package.viewer_assets_present){throw 'package receipt'}
@{pass=$true;tests=6;frameComponent=$w;sha=$sha;generatedOnly=$true;localViewOption=$true;wrongModeRejected=$true;blankUpdateSuppressed=$true;priorThresholdRejected=$true;activePaints=24;parentPresents=30;actualPresents=29;parentTrace=(Get-FileHash -LiteralPath "$r\redraw-delta\parent\stdout.txt").Hash;successorTrace=(Get-FileHash -LiteralPath "$r\redraw-delta\successor\stdout.txt").Hash;combinedSourceReceipt=(Get-FileHash -LiteralPath "$r\combined.stdout").Hash;manifest=(Get-FileHash -LiteralPath "$r\input-manifest.json").Hash}|ConvertTo-Json -Depth 10|Set-Content -LiteralPath "$out\terminal.json"
Get-Content -LiteralPath "$out\terminal.json"

