$ErrorActionPreference='Stop'
node tools/desktop.mjs
if($LASTEXITCODE){throw "HTML build failed"}
$cc="C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe";& $cc /nologo /target:winexe /win32icon:tools\FinalSprint.ico /out:release\FinalSprint.exe /resource:release\FinalSprint.html,Player /reference:System.Windows.Forms.dll tools\Desktop.cs /r:System.Security.dll /r:System.Management.dll /r:System.Drawing.dll tools\Lan.cs /r:tools\vendor\QRCoder.dll /resource:tools\vendor\QRCoder.dll,QRCoder
if($LASTEXITCODE){throw "Desktop build failed"}
