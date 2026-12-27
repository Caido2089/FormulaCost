# Windows, Python 3.12. Сборка из корня проекта через Build.bat.
from pathlib import Path
import importlib.util
root = Path(SPECPATH)
ort = Path(importlib.util.find_spec("ortools").origin).parent
dlls = [(str(p),'ortools/.libs') for p in (ort/'.libs').glob('*.dll')]
assets = [(str(root/'frontend'/s),'frontend') for s in ('app.ico','icons.js','lucide-LICENSE.txt')]
a = Analysis([str(root/"desktop_app.py")], pathex=[str(root)],
    binaries=dlls, datas=assets, hiddenimports=['PySide6.QtSvg'],
    excludes=['numpy','scipy','pandas','matplotlib','pytest','fastapi','uvicorn','tkinter',
              'PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','IPython','notebook'])
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='FormulaCost',console=False,
          debug=False,strip=False,upx=False,icon=str(root/'frontend/app.ico'))
