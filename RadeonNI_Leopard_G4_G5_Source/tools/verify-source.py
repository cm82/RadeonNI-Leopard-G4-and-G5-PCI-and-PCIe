"""Hash source files using Python 2.5+; optional exact/whitespace-equivalent shim."""
import hashlib, os, sys
manifest, root = sys.argv[1:3]
reference = sys.argv[3] if len(sys.argv)>3 else None
special = 'kext/RadeonNI/leopard.s'
for line in open(manifest, 'r'):
    digest,path = line.rstrip('\n').split('  ',1)
    data = open(os.path.join(root,path),'rb').read()
    if hashlib.sha256(data).hexdigest()==digest:
        continue
    if reference is not None and path==special:
        original=open(os.path.join(reference,'source',special),'rb').read()
        shim=open(os.path.join(reference,'compat','leopard-doUnmap.s'),'rb').read()
        if (hashlib.sha256(original).hexdigest()==digest and
            data.startswith(original) and data[len(original):].split()==shim.split()):
            continue
    raise SystemExit('Unexpected source change: '+path)
sys.stdout.write('Source integrity verified.\n')
