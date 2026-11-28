// Studio Niko Design — local RGB-D exchange with Niko Earth Street.
export const MAX_SCAN_BYTES=48*1024*1024;
const vec=(p,n)=>Array.isArray(p)&&p.length===n&&p.every(Number.isFinite);
function pngInfo(uri){
 if(typeof uri!=='string'||!uri.startsWith('data:image/png;base64,')||uri.length>24*1024*1024)throw Error('PNG intégré requis');
 const data=uri.slice(22);if(data.length<32||data.length%4||!/^[A-Za-z0-9+/]+={0,2}$/.test(data))throw Error('PNG base64 invalide');
 const bytes=Uint8Array.from(atob(data.slice(0,32)),x=>x.charCodeAt(0)),h=new DataView(bytes.buffer);
 if(h.getUint32(0)!==0x89504e47||h.getUint32(4)!==0x0d0a1a0a||h.getUint32(8)!==13||h.getUint32(12)!==0x49484452)throw Error('En-tête PNG invalide');
 const w=h.getUint32(16),height=h.getUint32(20);if(!w||!height||w>2048||height>2048)throw Error('Texture trop grande');return {w,height};
}
export function readTwinScan(raw){
 const b=raw,m=b?.mesh,t=b?.texture,q=b?.quality;
 if(b?.schema!=='niko-rgbd-bundle-v1'||b.unit!=='m'||!Array.isArray(m?.vertices)||m.vertices.length<3||m.vertices.length>60000||!m.vertices.every(p=>vec(p,3)&&p.every(x=>Math.abs(x)<=30))||!Array.isArray(m.faces)||!m.faces.length||m.faces.length>120000||!m.faces.every(f=>vec(f,3)&&new Set(f).size===3&&f.every(i=>Number.isInteger(i)&&i>=0&&i<m.vertices.length)))throw Error('Maillage RGB-D invalide');
 if(!q||!Number.isFinite(q.coverage)||q.coverage<0||q.coverage>1||typeof q.complete!=='boolean'||(q.complete&&q.coverage!==1)||!Array.isArray(t?.names)||!t.names.length||t.names.length>16||new Set(t.names).size!==t.names.length||!t.names.every(n=>typeof n==='string'&&/^camera-[0-9]+\.png$/.test(n))||!Array.isArray(t.png)||t.png.length!==t.names.length||!Array.isArray(t.uv)||t.uv.length!==m.vertices.length||!t.uv.every(p=>vec(p,2)&&p.every(x=>x>=0&&x<=1))||!Array.isArray(t.faceMaterial)||t.faceMaterial.length!==m.faces.length||!t.faceMaterial.every(i=>Number.isInteger(i)&&i>=0&&i<t.names.length))throw Error('Textures ou couverture invalides');
 let pixels=0,bytes=0;for(const uri of t.png){const {w,height}=pngInfo(uri);pixels+=w*height;bytes+=uri.length;if(pixels>24*1024*1024||bytes>MAX_SCAN_BYTES)throw Error('Budget textures dépassé');}
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];for(const p of m.vertices)for(let k=0;k<3;k++){min[k]=Math.min(min[k],p[k]);max[k]=Math.max(max[k],p[k]);}
 const size=max.map((v,k)=>v-min[k]);if(size[1]<.2||size[1]>2.5||size[0]>2.5||size[2]>2.5)throw Error('Isolez un sujet humain, sans pièce ni mobilier (volume maximal 2,5 m)');
 return {mesh:m,texture:t,quality:q,min,max,size};
}
export async function makeTwinModel(T,scan){
 const geo=new T.BufferGeometry(),materials=[],root=new T.Group();let mesh=null;try{
 const {mesh:m,texture:t,min,max}=scan,center=[(min[0]+max[0])/2,min[1],(min[2]+max[2])/2];
 geo.setAttribute('position',new T.Float32BufferAttribute(m.vertices.flatMap(p=>p.map((x,k)=>x-center[k])),3));geo.setAttribute('uv',new T.Float32BufferAttribute(t.uv.flat(),2));
 const indices=[];for(let j=0;j<t.png.length;j++){const begin=indices.length;for(let k=0;k<m.faces.length;k++)if(t.faceMaterial[k]===j)indices.push(...m.faces[k]);if(indices.length>begin)geo.addGroup(begin,indices.length-begin,j);const uri=t.png[j],{w,height}=pngInfo(uri),im=new Image();im.src=uri;await im.decode();if(im.naturalWidth!==w||im.naturalHeight!==height)throw Error('Dimensions incohérentes');const canvas=document.createElement('canvas');canvas.width=w;canvas.height=height;const c=canvas.getContext('2d');if(!c)throw Error('Canvas indisponible');c.drawImage(im,0,0);const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;map.wrapS=map.wrapT=T.ClampToEdgeWrapping;materials.push(new T.MeshBasicMaterial({map,side:T.DoubleSide,toneMapped:false}));}
 geo.setIndex(indices);geo.computeVertexNormals();geo.computeBoundingSphere();mesh=new T.Mesh(geo,materials);mesh.name='NikoMeasuredHuman';root.add(mesh);root.name='NikoHumanTwin';root.userData={source:'Niko Earth Street RGB-D',measured:true,coverage:scan.quality.coverage,complete:scan.quality.complete,rigged:false};return root;
 }catch(e){geo.dispose();for(const m of materials){m.map?.dispose();m.dispose();}throw e;}
}
// Only existing, genuinely skinned models with locomotion clips qualify for game export.
export function gameReadiness(root,clips){
 let skinned=false;root?.traverse?.(n=>{if(n.isSkinnedMesh&&n.skeleton?.bones?.length&&n.geometry?.getAttribute?.('skinIndex')&&n.geometry?.getAttribute?.('skinWeight'))skinned=true;});
 const has=name=>clips.some(c=>Number.isFinite(c.duration)&&c.duration>0&&c.tracks?.length&&new RegExp('(^|[ _|.-])'+name+'([ _|.-]|$)','i').test(c.name));
 return {skinned,idle:has('idle'),walk:has('walk'),ready:skinned&&has('idle')&&has('walk')};
}
