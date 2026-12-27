$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
[ComImport, Guid("00021401-0000-0000-C000-000000000046")]
class ShellLinkObject {}
[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
interface IShellLinkW {
 void GetPath(IntPtr p, int n, IntPtr data, int flags);
 void GetIDList(IntPtr a); void SetIDList(IntPtr a);
 void GetDescription(IntPtr p, int n);
 void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
 void GetWorkingDirectory(IntPtr p, int n);
 void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
 void GetArguments(IntPtr p, int n);
 void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
 void GetHotkey(IntPtr p); void SetHotkey(short k);
 void GetShowCmd(IntPtr p); void SetShowCmd(int k);
 void GetIconLocation(IntPtr p,int n,IntPtr i);
 void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int index);
 void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s,int flags);
 void Resolve(IntPtr hwnd,int flags);
 void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
}
public static class FormulaCostLink {
 public static void Create(string root,string path) {
  IShellLinkW link=(IShellLinkW)new ShellLinkObject();
  if(System.IO.File.Exists(root+@"\FormulaCost.exe")) {
   link.SetPath(root+@"\FormulaCost.exe");
   link.SetIconLocation(root+@"\FormulaCost.exe",0);
  } else {
   link.SetPath(root+@"\.venv\Scripts\pythonw.exe");
   link.SetArguments("\""+root+"\\desktop_app.py\"");
   link.SetIconLocation(root+@"\frontend\app.ico",0);
  }
  link.SetWorkingDirectory(root);
  link.SetDescription("FormulaCost");
  ((IPersistFile)link).Save(path,true);
 }
}
'@
$root = $PSScriptRoot
$path = [Environment]::GetFolderPath('DesktopDirectory') + '\FormulaCost.lnk'
[FormulaCostLink]::Create($root, $path)
Get-Item -LiteralPath $path | Select-Object FullName,Length
