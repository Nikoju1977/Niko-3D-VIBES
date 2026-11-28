// Studio Niko Design — operator-calibrated human scan rig. Not anatomical measurement.
import {directionQuaternion} from './niko-avatar.js';
export const JOINTS=[['hips',null],['spine','hips'],['head','spine'],['leftShoulder','spine'],['leftElbow','leftShoulder'],['leftWrist','leftElbow'],['rightShoulder','spine'],['rightElbow','rightShoulder'],['rightWrist','rightElbow'],['leftHip','hips'],['leftKnee','leftHip'],['leftAnkle','leftKnee'],['rightHip','hips'],['rightKnee','rightHip'],['rightAnkle','rightKnee']];
const byName=new Map(JOINTS.map(([name,parent],i)=>[name,{parent,i}]));
const sub=(a,b)=>a.map((v,i)=>v-b[i]),dist=(a,b)=>Math.hypot(...sub(a,b));
export function estimateJoints(width,height){
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<.2||width>2.5||height<1.1||height>2.3)throw Error('Sujet entier debout requis pour le rig expérimental');
 const x=Math.min(width*.22,height*.12),out={hips:[0,height*.53,0],spine:[0,height*.78,0],head:[0,height*.92,0]};
 for(const [side,sign] of [['left',1],['right',-1]]){
  out[side+'Shoulder']=[sign*x,height*.80,0];out[side+'Elbow']=[sign*width*.36,height*.68,0];out[side+'Wrist']=[sign*width*.46,height*.56,0];
  out[side+'Hip']=[sign*height*.055,height*.51,0];out[side+'Knee']=[sign*height*.06,height*.28,0];out[side+'Ankle']=[sign*height*.06,height*.045,0];
 }return Object.fromEntries(Object.entries(out).map(([k,p])=>[k,p.map(x=>Math.round(x*1000)/1000)]));
}
export function validateJoints(raw,bounds){
 if(!raw||typeof raw!=='object'||Array.isArray(raw)||Object.keys(raw).length!==JOINTS.length)throw Error('15 articulations requises');
 const out={};for(const [n,p] of JOINTS){const v=raw[n];if(!Array.isArray(v)||v.length!==3||!v.every((x,k)=>Number.isFinite(x)&&x>=bounds.min[k]-.12&&x<=bounds.max[k]+.12))throw Error('Articulation hors du relevé : '+n);out[n]=[...v];if(p){const d=dist(v,out[p]);if(d<.025||d>.85)throw Error('Longueur de segment incohérente : '+n);}}
 if(!(out.head[1]>out.spine[1]&&out.spine[1]>out.hips[1]))throw Error('Ordre vertical du tronc invalide');
 for(const side of ['left','right'])if(!(out[side+'Hip'][1]>out[side+'Knee'][1]&&out[side+'Knee'][1]>out[side+'Ankle'][1]))throw Error('Ordre des jambes invalide');
 if(out.leftShoulder[0]<=out.rightShoulder[0]||out.leftHip[0]<=out.rightHip[0])throw Error('Le sujet doit faire face à +Z ; gauche du sujet = +X');
 return out;
}
export function pointSegmentDistance(p,a,b){const ab=sub(b,a),ap=sub(p,a),l=ab.reduce((s,v)=>s+v*v,0),u=l?Math.max(0,Math.min(1,ab.reduce((s,v,i)=>s+v*ap[i],0)/l)):0;return dist(p,a.map((v,i)=>v+u*ab[i]));}
export function skinForPoint(p,joints){
 const segments=[['hips','spine'],['spine','head'],['head','head']];
 for(const s of ['left','right'])segments.push([s+'Shoulder',s+'Elbow'],[s+'Elbow',s+'Wrist'],[s+'Wrist',s+'Wrist'],[s+'Hip',s+'Knee'],[s+'Knee',s+'Ankle'],[s+'Ankle',s+'Ankle']);
 const values=segments.map(([a,b])=>({id:byName.get(a).i,d:pointSegmentDistance(p,joints[a],joints[b])})).sort((a,b)=>a.d-b.d);
 const nearest=values.slice(0,3),w=nearest.map(v=>1/Math.pow(Math.max(.015,v.d),3)),sum=w.reduce((a,b)=>a+b,0);return {indices:[...nearest.map(v=>v.id),0],weights:[...w.map(v=>v/sum),0]};
}
export function buildScanRig(T,mesh,joints){
 if(mesh.isSkinnedMesh||!mesh.geometry?.getAttribute('position'))throw Error('Maillage statique requis');
 const geo=mesh.geometry.clone(),p=geo.getAttribute('position'),indices=new Uint16Array(p.count*4),weights=new Float32Array(p.count*4);
 for(let i=0;i<p.count;i++){const w=skinForPoint([p.getX(i),p.getY(i),p.getZ(i)],joints);indices.set(w.indices,i*4);weights.set(w.weights,i*4);}
 geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(indices,4));geo.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));
 const bones=JOINTS.map(([name,parent])=>{const b=new T.Bone();b.name=name;const q=parent?sub(joints[name],joints[parent]):joints[name];b.position.fromArray(q);return b;});
 for(const [name,parent] of JOINTS)if(parent)bones[byName.get(parent).i].add(bones[byName.get(name).i]);
 const skinned=new T.SkinnedMesh(geo,mesh.material);skinned.name='NikoRiggedHuman';skinned.add(bones[0]);skinned.updateMatrixWorld(true);skinned.bind(new T.Skeleton(bones));skinned.normalizeSkinWeights();skinned.frustumCulled=false;
 const clips=[];
 for(const [name,duration,amp] of [['Idle',2,0],['Walk',1.1,.38],['Run',.75,.65]]){
  const times=[0,duration*.25,duration*.5,duration*.75,duration],tracks=[];
  for(const [bone] of JOINTS){const side=bone.startsWith('left')?1:bone.startsWith('right')?-1:0;let rest=new T.Quaternion();
   if(bone.endsWith('Shoulder')){const prefix=side===1?'left':'right',r=directionQuaternion(sub(joints[prefix+'Elbow'],joints[bone]),[side*.10,-1,0]);if(r)rest.fromArray(r);}
   const values=[];for(let i=0;i<times.length;i++){const wave=Math.sin(i*Math.PI/2)*side,axis=new T.Vector3(1,0,0);let angle=0;
    if(bone.endsWith('Hip'))angle=amp*wave;else if(bone.endsWith('Knee'))angle=-Math.max(0,-wave)*amp*1.35;else if(bone.endsWith('Shoulder'))angle=-amp*wave*.65;else if(bone.endsWith('Elbow'))angle=.10+Math.abs(wave)*amp*.3;else if(bone==='spine')angle=.025*Math.sin(i*Math.PI/2);
    const q=new T.Quaternion().setFromAxisAngle(axis,angle).multiply(rest);values.push(q.x,q.y,q.z,q.w);
   }tracks.push(new T.QuaternionKeyframeTrack(bone+'.quaternion',times,values));}
  clips.push(new T.AnimationClip(name,duration,tracks));
 }
 return {mesh:skinned,clips};
}
