"""Optional one-time public weight setup. Never reads a company file or runs in a benchmark."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen


MODELS = {
    'minilm': ('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',{
        'model.onnx':'10f7a088420252b26caf819236ca2c9d2987afd0fc06fec7553b542a5655a05a',
        'tokenizer.json':'2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8'}),
    'e5': ('intfloat/multilingual-e5-small',{
        'model.onnx':'ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665',
        'tokenizer.json':'0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39'})
}


def prepare(out):
    if out.exists():
        raise ValueError('Choose a fresh local weights folder')
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temp:
        target = Path(temp)/'encoders'
        for name,(model,files) in MODELS.items():
            (target/name).mkdir(parents=True)
            for filename,expected in files.items():
                remote = 'onnx/model.onnx' if filename=='model.onnx' else filename
                print('Checking',model,remote,flush=True)
                url = 'https://huggingface.co/'+model+'/resolve/main/'+remote
                h = sha256()
                with urlopen(url,timeout=120) as response, (target/name/filename).open('xb') as f:
                    while chunk:=response.read(1024*1024):
                        if f.tell()+len(chunk)>500_000_000:
                            raise ValueError('Unexpected model size')
                        h.update(chunk)
                        f.write(chunk)
                if h.hexdigest()!=expected:
                    raise ValueError('Unexpected file digest for '+model+'/'+remote)
        target.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download-to',type=Path,required=True,help='fresh folder for both encoders (~967 MB)')
    prepare(parser.parse_args().download_to)
