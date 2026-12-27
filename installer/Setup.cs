using System;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
using System.Runtime.InteropServices;

class Setup {
    [STAThread]
    static int Main(string[] args) {
        bool smoke = args.Length == 1 && args[0] == "--test-install";
        try {
            string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","FormulaCost");
            if (args.Length == 1 && args[0] == "--check") {
                using (var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload")) {
                    return input != null && input.Length > 0 && input.ReadByte()==77 && input.ReadByte()==90 ? 0 : 1;
                }
            }
            if (smoke) root=Path.Combine(Path.GetTempPath(),"FormulaCost-"+Guid.NewGuid().ToString("N"));
            if (!smoke && MessageBox.Show("Установить FormulaCost 2.1 в папку\n" + root + "\nи создать ярлык на рабочем столе?\nСуществующие данные не переносятся. Закройте приложение перед обновлением.", "FormulaCost", MessageBoxButtons.YesNo) != DialogResult.Yes) return 0;
            Directory.CreateDirectory(root);
            string file = Path.Combine(root,"FormulaCost.exe");
            string temp = Path.Combine(root,Guid.NewGuid().ToString()+".tmp");
            using (var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
            using (var output = new FileStream(temp,FileMode.CreateNew,FileAccess.Write)) input.CopyTo(output);
            if (File.Exists(file)) File.Replace(temp,file,file+".previous");
            else File.Move(temp,file);
            foreach(string name in new string[] {"LICENSE","lucide-LICENSE.txt","README.md"}) {
                using (var input=Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
                using (var output=File.Create(Path.Combine(root,name))) input.CopyTo(output);
            }
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            var link=shell.CreateShortcut(Path.Combine(smoke ? root : Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"FormulaCost 2.1.lnk"));
            link.TargetPath=file;
            link.WorkingDirectory=root;
            link.Save();
            if (smoke) {
                var info = new System.Diagnostics.ProcessStartInfo(file, "--check");
                info.UseShellExecute = false;
                info.EnvironmentVariables["QT_QPA_PLATFORM"]="offscreen";
                info.WorkingDirectory = root;
                info.CreateNoWindow = true;
                using (var app=System.Diagnostics.Process.Start(info)) {
                    if (!app.WaitForExit(180000)) return 3;
                    return app.ExitCode;
                }
            }
            MessageBox.Show("FormulaCost установлен. Откройте ярлык FormulaCost 2.1.");
            return 0;
        } catch(Exception e) {
            if (smoke) return 2;
            MessageBox.Show(e.Message,"FormulaCost");
            return 1;
        }
    }
}
