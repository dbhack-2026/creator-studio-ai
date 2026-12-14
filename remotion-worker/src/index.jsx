import React from 'react';
import {AbsoluteFill, Composition, OffthreadVideo, interpolate, registerRoot, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';

const Documentary = ({title}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const opacity = interpolate(frame,[0,Math.round(fps*.35),Math.round(fps*2),Math.round(fps*3)],[0,1,1,0],{extrapolateLeft:'clamp',extrapolateRight:'clamp'});
  const lift = interpolate(frame,[0,Math.round(fps*.6)],[28,0],{extrapolateRight:'clamp'});
  return <AbsoluteFill style={{backgroundColor:'#081019'}}>
    <OffthreadVideo src={staticFile('source.mp4')} style={{width,height,objectFit:'cover'}} />
    <AbsoluteFill style={{pointerEvents:'none',background:'linear-gradient(180deg, rgba(4,12,24,0.58), transparent 26%)',opacity}} />
    <div style={{position:'absolute',top:height*.065,left:width*.065,right:width*.065,opacity,transform:'translateY('+lift+'px)',fontFamily:'Arial, sans-serif',color:'white',textShadow:'0 2px 10px #000'}}>
      <div style={{height:5,width:width*.1,backgroundColor:'#6ed6ce',marginBottom:18}}/>
      <div style={{fontSize:Math.round(width*.045),fontWeight:700,letterSpacing:-1,lineHeight:1.12}}>{title}</div>
    </div>
  </AbsoluteFill>;
};
registerRoot(() => <Composition id="Documentary" component={Documentary} fps={30} width={1080} height={1920} durationInFrames={90} defaultProps={{title:'Documentary',frames:90,width:1080,height:1920}} calculateMetadata={({props})=>({durationInFrames:props.frames,width:props.width,height:props.height})} />);
