import argparse
import json
from pathlib import Path
from .engine import render

def main():
    parser=argparse.ArgumentParser(description="Render a video from a JSON storyboard")
    parser.add_argument("spec",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--resolution",type=int,choices=[360,720,1080],default=1080)
    args=parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("Output folder must be empty to prevent overwriting a video")
    print(json.dumps(render(json.loads(args.spec.read_text(encoding="utf-8")),args.output,args.resolution),indent=2))

if __name__=="__main__":
    main()
