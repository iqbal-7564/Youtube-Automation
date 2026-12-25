import React from 'react';
import {AbsoluteFill, Composition, registerRoot, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
type Props={frames:number};
const BrandOverlay:React.FC<Props>=({frames})=>{
  const frame=useCurrentFrame();const {width}=useVideoConfig();
  const reveal=interpolate(frame,[0,12],[0,1],{extrapolateRight:'clamp'});
  return <AbsoluteFill style={{fontFamily:'DejaVu Sans, sans-serif',color:'#fff'}}>
    <div style={{position:'absolute',top:40,left:60,display:'flex',alignItems:'center',gap:14,padding:'13px 20px',background:'#101619',opacity:reveal}}>
      <div style={{height:25,width:6,background:'#E9C477'}}/>
      <span style={{fontSize:29,fontWeight:800,letterSpacing:2}}>VISIONARY MINDS</span>
    </div>
    <div style={{position:'absolute',bottom:18,left:0,width:width*(frame+1)/Math.max(1,frames),height:6,background:'#E9C477'}}/>
  </AbsoluteFill>;
};
const Root:React.FC=()=> <Composition id="BrandOverlay" component={BrandOverlay} width={1080} height={1920} fps={30} durationInFrames={150} defaultProps={{frames:150}} calculateMetadata={({props})=>({durationInFrames:props.frames})}/>;
registerRoot(Root);
