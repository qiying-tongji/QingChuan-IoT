from pathlib import Path
import sys,importlib.metadata as md,zipfile,hashlib
import os
os.chdir(Path(__file__).resolve().parents[1])
root=Path('dist/QingChuan')
with (root/'ThirdPartyNotices.txt').open('w',encoding='utf-8-sig') as out:
    out.write('Python '+sys.version+'\n')
    lic=Path(sys.base_prefix)/'LICENSE.txt'
    if lic.exists():out.write(lic.read_text(errors='replace'))
    for line in Path('requirements.txt').read_text(encoding='ascii').splitlines():
        d=md.distribution(line.split('==')[0])
        out.write('\n\n'+line+'\n')
        for f in d.files or []:
            if f.name.lower().startswith(('license','copying','notice')) and f.suffix in ('','.txt','.md','.rst'):
                out.write(str(f)+'\n'+f.locate().read_text(encoding='utf8',errors='replace'))
z=Path('dist/QingChuan-Windows-x64.zip')
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as a:
    for p in root.rglob('*'):
        if p.is_file():a.write(p,p.relative_to(root.parent))
target=Path('build/zip-check')
with zipfile.ZipFile(z) as a:
    a.extractall(target)
    for name in a.namelist():
        assert (target/name).read_bytes()==(root.parent/name).read_bytes()
    print('matched',len(a.namelist()),'files')
print(z.stat().st_size)
Path('dist/SHA256.txt').write_text(hashlib.sha256(z.read_bytes()).hexdigest()+'  '+z.name+'\n')
