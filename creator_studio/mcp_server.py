"""MCP tools for local clients. The default stdio transport is private."""
import argparse
from mcp.server.fastmcp import FastMCP
from .engine import search_stock
from .jobs import submit,status

mcp=FastMCP("Creator Studio AI",host="127.0.0.1",port=8765)

@mcp.tool()
def create_video(title: str, scenes: list[dict[str,str]], format: str="vertical",
                 voice: str="bm_george", tts: str="espeak", stock: bool=False) -> dict:
    """Render original narration and visuals into an MP4; each scene has narration, optional heading and stock query. Never publishes."""
    return submit(dict(title=title,scenes=scenes,format=format,voice=voice,tts=tts,stock=stock))

@mcp.tool()
def get_job_status(job_id:str)->dict:
    """Return persisted render status, credits for source footage, and local preview path if complete."""
    return status(job_id)

@mcp.tool()
def find_stock_footage(query:str,orientation:str="portrait",limit:int=5)->list[dict]:
    """Search Pexels using an optional free API key; returns source attribution."""
    return search_stock(query,orientation,limit)

@mcp.tool()
def review_video(job_id:str)->dict:
    """Get local output paths for a completed job. No external uploads."""
    result=status(job_id)
    if result["state"]=="completed":
        result["files"]={"video":f"{job_id}/final.mp4","captions":f"{job_id}/captions.srt"}
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--transport",choices=["stdio","streamable-http"],default="stdio")
    args=parser.parse_args()
    mcp.run(transport=args.transport)

if __name__=="__main__":
    main()
