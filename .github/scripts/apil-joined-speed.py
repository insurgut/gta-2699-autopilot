"""APIL 0.2.33: apply explicit section speed to directed coincident joined passes."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os,subprocess

archive=Path('source/APIL-source.zip')
with ZipFile(archive) as z:
    assert z.testzip() is None
    version=z.read('src/apil_release.hpp').decode().split('apilVersion[]="',1)[1].split('"',1)[0]
    if tuple(map(int,version.split('.')))>=(0,2,33):
        print('Joined section speed already applied:',version);raise SystemExit(0)
    assert version=='0.2.32',version
    items=z.infolist();assert len(items)<=500 and sum(i.file_size for i in items)<=80*1024*1024
    for item in items:
        name=PurePosixPath(item.filename)
        assert not name.is_absolute() and '..' not in name.parts and '\\' not in item.filename
        assert (item.external_attr>>16)&0o170000!=0o120000
    source={i.filename:z.read(i) for i in items if not i.is_dir()}

patch=Path(__file__).with_suffix('.patch').resolve()
with TemporaryDirectory(prefix='joined-speed-',dir=archive.resolve().parent.parent) as temp:
    root=Path(temp).resolve();assert root.parent==archive.resolve().parent.parent
    for name,body in source.items():
        target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body)
    subprocess.run(['git','init','-q',str(root)],check=True)
    subprocess.run(['git','-c','core.autocrlf=false','apply','--check',str(patch)],cwd=root,check=True)
    subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=nowarn',str(patch)],cwd=root,check=True)
    files={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts}
    assert b'inheritCoincidentSpeedLimits' in files['src/section_overlap.hpp']
    assert b'explicitSectionLimit' in files['src/controller.cpp']
    assert b'apilVersion[]="0.2.33"' in files['src/apil_release.hpp']
    assert b'editReverseRouteSection' in files['src/reverse_sections.hpp']
temporary=archive.with_suffix('.0.2.33.tmp')
with ZipFile(temporary,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(temporary) as z:assert z.testzip() is None
os.replace(temporary,archive)
print('APIL 0.2.33: joined section speeds and explicit governor applied')
