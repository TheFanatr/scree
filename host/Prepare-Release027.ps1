param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-F0-9]{64}$')][string]$ExpectedBackend,
 [Parameter(Mandatory=$true)][ValidatePattern('^[A-F0-9]{64}$')][string]$ExpectedAcceptance
)
$ErrorActionPreference='Stop'
$r=$PSScriptRoot
$p="$HOME\iSS-Local-KeyRelease-Release-1804"
$b="$HOME\iSS-Native-Viewer-Backend-1831"
if(Test-Path -LiteralPath "$r\payload"){throw 'already staged'}
foreach($f in @('build-sdk-exit.txt','wrapper-exit.txt')){if((Get-Content -LiteralPath "$b\$f" -Raw).Trim()-ne'0'){throw "compile incomplete $f"}}
if((Get-FileHash -LiteralPath "$b\input-manifest.json").Hash-ne'18F0EDEA539F1A3DEE07FF72E22F103BEB8CCF172D6FD1DF1F0EBAFF236F4514'){throw 'backend input pin'}
$receipt="$b\compiled-acceptance\terminal.json"
if((Get-FileHash -LiteralPath $receipt).Hash-ne$ExpectedAcceptance){throw 'acceptance pin'}
$e=Get-Content -LiteralPath $receipt -Raw|ConvertFrom-Json
if(!$e.pass-or !$e.generatedOnly-or $e.tests-ne6-or $e.sha-ne$ExpectedBackend-or !$e.frameComponent.actual_local_view_reopen-or $e.frameComponent.reopen_present_count-ne15-or !$e.blankUpdateSuppressed-or $e.activePaints-ne24-or $e.parentPresents-ne30-or $e.actualPresents-ne29-or !$e.wrongModeRejected){throw 'missing exact compiled acceptance'}
foreach($w in '830x550','480x670'){if(@(Select-String -LiteralPath "$b\compiled-acceptance\health\stdout.txt" -SimpleMatch "PASS $w, own native caption exact").Count-ne3){throw 'native health title evidence'}}
$new="$b\build-output-sdk\iShareScreen-native.exe"
if((Get-FileHash -LiteralPath $new).Hash-ne$ExpectedBackend){throw 'compiled artifact pin'}
$compact="$HOME\iSS-Workspace-Native-Viewer-1830-Compact\scree-receipt.json"
$transport="$HOME\iSS-WebView-Generated-Transport-1837\scree-receipt.json"
$video="$HOME\iSS-WebView-Generated-Video-1851-Responsive\scree-receipt.json"
if((Get-FileHash -LiteralPath $video).Hash-ne'46C9F1684DB5F6AC226E2D15A8DCFEF01ECDAA626625CDD7A3060425CEB9D880'-or !(Get-Content -LiteralPath $video -Raw|ConvertFrom-Json).verified){throw 'responsive generated video archive pin'}
if((Get-FileHash -LiteralPath $compact).Hash-ne'42E80EF0DFF81E957634649E42D8F6B8E1DAFD74FE067310E2DD7B1F6066B38C'-or(Get-FileHash -LiteralPath $transport).Hash-ne'A0B793EA1B858F1433DE9E692DA952C8A1DE44BE9BD8FDD4E8B20F198C8D332E'){throw 'source/transport archive pin'}
if(!(Get-Content -LiteralPath $compact -Raw|ConvertFrom-Json).verified-or!(Get-Content -LiteralPath $transport -Raw|ConvertFrom-Json).verified){throw 'archive verification'}
if((Get-FileHash -LiteralPath "$p\package-receipt-026.json").Hash-ne'6A6A3BEFEEFC4C41D9D6CD40073058E22A387590A5BE25C6E70DB776937A89D9'){throw 'parent receipt'}
$old=Get-Content -LiteralPath "$p\package-receipt-026.json" -Raw|ConvertFrom-Json
$inputs=[ordered]@{
 'Program.cs'='5EA77423786CCB150023601BE57225A83D376FEE4DB4D31C8B828E3D13F9A34B'
 'PreviewWorkspace.cs'='7369115EAA55300EB73F587CEE41603117B8CBBD894956BA72EF7DD9B904679D'
 'LocalWorkspaceForm.cs'='34AA42199C5BF0FF3040755939F356AEAD741B6CA115DC38FF60F4722E5D4FB7'
 'OwnedViewerAdmission.cs'='D71EF69D57DAF1A5020966D41A8ECFDDF008F2927268D78B80D1BCBA4BC1AF3A'
 'TracePreviewLauncher.csproj'='CD58AE04478DCF1AFFDE668ACE7FDE2EADE34BADC6F5037E2780416D631EEE6D'
 'NuGet.Config'='E497501960554D323EEF45860C14474958ACCD1AE7F3AE6F95B10E4C1D340401'
 'refs/Microsoft.Web.WebView2.Core.dll'='E6C517412C245C0F0D65FC494D4F7BF883EBA3CFD7023C3F66CC1FE774EC0A22'
 'refs/Microsoft.Web.WebView2.WinForms.dll'='D7F597DB7B483F412DF4319E626971454BD784D59C5F700D23CB01F5F3539074'
}
foreach($k in $inputs.Keys){if((Get-FileHash -LiteralPath (Join-Path $r $k)).Hash-ne$inputs[$k]){throw "host input mismatch $k"}}
$f="$r\Program.cs";$text=[IO.File]::ReadAllText($f)
if(([regex]::Matches($text,[regex]::Escape($old.backend.ToUpper()))).Count-ne1-or([regex]::Matches($text,'0\.1\.0\.26')).Count-ne1){throw 'exact parent host anchor'}
[IO.File]::WriteAllText($f,$text.Replace($old.backend.ToUpper(),$ExpectedBackend).Replace('0.1.0.26','0.1.0.27'),[Text.UTF8Encoding]::new($false))
$env:DOTNET_CLI_TELEMETRY_OPTOUT='1'
& 'C:\Program Files\dotnet\dotnet.exe' build "$r\TracePreviewLauncher.csproj" -c Release -o "$r\out" --configfile "$r\NuGet.Config" -p:NuGetAudit=false --disable-build-servers -p:UseSharedCompilation=false *> "$r\build.log"
$code=$LASTEXITCODE;[IO.File]::WriteAllText("$r\build.exit",[string]$code);if($code-ne0){throw 'launcher compile'}
$members=[ordered]@{}
foreach($prop in $old.members.PSObject.Properties){$src=Join-Path "$p\payload" $prop.Name;if((Get-FileHash -LiteralPath $src).Hash-ne$prop.Value){throw "old member $($prop.Name)"};$dst=Join-Path "$r\payload" $prop.Name;New-Item -ItemType Directory -Force -Path (Split-Path $dst)|Out-Null;Copy-Item -LiteralPath $src -Destination $dst}
Copy-Item -LiteralPath $new -Destination "$r\payload\preview\iShareScreen-native.exe" -Force
Copy-Item -LiteralPath "$r\out\TracePreviewLauncher.dll" -Destination "$r\payload\TracePreviewLauncher.dll" -Force
foreach($prop in $old.members.PSObject.Properties){$h=(Get-FileHash -LiteralPath (Join-Path "$r\payload" $prop.Name)).Hash.ToLower();$members[$prop.Name]=$h;if($prop.Name-notin @('preview/iShareScreen-native.exe','TracePreviewLauncher.dll')-and$h-ne$prop.Value){throw 'unexpected delta'}}
if($members['preview/iShareScreen-native.exe']-ne$ExpectedBackend){throw 'copied backend mismatch'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip="$r\iShareScreen-OwnedViewerWorkspaces-0.1.0.27.zip";[IO.Compression.ZipFile]::CreateFromDirectory("$r\payload",$zip,[IO.Compression.CompressionLevel]::Optimal,$false)
[IO.Compression.ZipFile]::ExtractToDirectory($zip,"$r\cold-027")
foreach($key in $members.Keys){if((Get-FileHash -LiteralPath (Join-Path "$r\cold-027" $key)).Hash-ne$members[$key]){throw 'cold mismatch'}}
if(@(Get-ChildItem -LiteralPath "$r\cold-027" -Recurse -File).Count-ne20){throw 'member count'}
$archiveSha=(Get-FileHash -LiteralPath $zip).Hash.ToLower()
$rec=[ordered]@{version='0.1.0.27';changed=@('preview/iShareScreen-native.exe','TracePreviewLauncher.dll');previous=(Get-FileHash -LiteralPath "$p\package-receipt-026.json").Hash.ToLower();members=$members;backend=$members['preview/iShareScreen-native.exe'];compiledEvidence=$ExpectedAcceptance;compactSource=(Get-FileHash -LiteralPath $compact).Hash;transportSource=(Get-FileHash -LiteralPath $transport).Hash;videoSource=(Get-FileHash -LiteralPath $video).Hash;scope='Independent native browser-viewer workspace tabs, scoped local bridge ownership and exact local child announcements; generated native layout, actual WebTransport and synthetic H264 decoded video checked; responsive embedded controls; no connected remote-input/video acceptance; native desktop viewer remains separate';archiveSha=$archiveSha;coldVerified=20;activeSessionTouched=$false;screenPixelsRecorded=$false}
$rec|ConvertTo-Json -Depth 5|Set-Content -LiteralPath "$r\stage-receipt.json"
$test="$r\native-test-cold";New-Item -ItemType Directory -Path $test|Out-Null
foreach($flag in @('--self-test','--workspace-origin-self-test','--workspace-viewer-admission-self-test','--workspace-multiple-self-test')){
  $proc=Start-Process -FilePath "$r\cold-027\TracePreviewLauncher.exe" -ArgumentList $flag -WorkingDirectory $test -WindowStyle Hidden -PassThru
  if(!$proc.WaitForExit(90000)){throw "Native generated test timeout $flag PID $($proc.Id)"}
  $proc.ExitCode|Set-Content -LiteralPath "$test\$($flag.TrimStart('-')).exit";if($proc.ExitCode-ne0){throw "native test failed $flag"}
}
$rec.selfTest=0;$rec.originTest=0;$rec.admissionTest=0;$rec.tabTest=0
$rec.tabWitness=(Get-FileHash -LiteralPath "$test\multi-result.txt").Hash
$rec.admissionWitness=(Get-FileHash -LiteralPath "$test\viewer-admission-result.txt").Hash
$rec|ConvertTo-Json -Depth 5|Set-Content -LiteralPath "$r\package-receipt-027.json"
Get-Content -LiteralPath "$r\package-receipt-027.json" -Tail 14

