"""Real Chromium WebGL integration, software GPU; no personal portrait or camera."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from playwright.sync_api import sync_playwright, expect
import struct, json
from urllib.request import urlopen
root = Path(__file__).resolve().parents[1] / 'public-build'
server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(root)))
Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--use-angle=swiftshader','--enable-unsafe-swiftshader','--enable-webgl'])
        page = browser.new_page(viewport={'width':1280,'height':900},accept_downloads=True)
        errors=[]
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='domcontentloaded')
        page.locator('[data-mode=avatar]').click()
        page.locator('#morphPrompt').fill('Transforme-moi en singe cyberpunk bleu')
        page.locator('#morphApply').click()
        expect(page.locator('#morphStatus')).to_contain_text('Créature 3D procédurale : ape',timeout=90000)
        expect(page.locator('#realAvatarStage canvas')).to_be_visible()
        assert page.locator('#realAvatarStage canvas').evaluate("(c)=>c.width>100&&c.height>100&&!!c.getContext('webgl2')")
        with page.expect_download(timeout=30000) as info:
            page.locator('#realAvatarPng').click()
        png=Path(info.value.path()).read_bytes()
        assert png[:4]==bytes([137,80,78,71]) and len(png)>1000
        with page.expect_download(timeout=60000) as info:
            page.locator('#morphExport').click()
        glb=Path(info.value.path()).read_bytes()
        # Record actual rendered frames and verify container and browser decode.
        page.locator('#assetVideo').click()
        expect(page.locator('#assetVideo')).to_have_text('Arrêter et exporter')
        # Change the rendered exposure so even a slow software encoder receives changing frames.
        for exposure in ['80','125','100']:
            page.locator('#realAvatarExposure').fill(exposure)
            page.wait_for_timeout(650)
        page.locator('#assetVideo').click()
        expect(page.locator('#assetVideoStatus')).to_contain_text('Vidéo prête',timeout=30000)
        with page.expect_download(timeout=15000) as clip_info:
            page.locator('#assetVideoDownload').click()
        clip=Path(clip_info.value.path()).read_bytes()
        assert len(clip)>1000 and (clip[:4]==bytes.fromhex('1a45dfa3') or clip[4:8]==b'ftyp')
        import base64
        decoded=page.evaluate("""async data=>{const b=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),u=URL.createObjectURL(new Blob([b],{type:b[0]===26?'video/webm':'video/mp4'})),v=document.createElement('video');try{return await new Promise((ok,fail)=>{let timer=setTimeout(()=>fail(Error('video decode timeout')),10000);v.onloadeddata=()=>{clearTimeout(timer);ok(v.videoWidth>0&&v.videoHeight>0)};v.onerror=()=>{clearTimeout(timer);fail(Error('video decode failed'))};v.src=u;v.load();});}finally{URL.revokeObjectURL(u)}}""",base64.b64encode(clip).decode())
        assert decoded
        page.locator('#assetVideoDiscard').click()
        expect(page.locator('#assetVideoDownload')).to_be_disabled()
        print('Video recording: actual WebGL frames exported and decoded')
        magic,version,length=struct.unpack_from('<III',glb)
        assert magic==0x46546c67 and version==2 and length==len(glb)
        n,kind=struct.unpack_from('<II',glb,12)
        doc=json.loads(glb[20:20+n])
        assert kind==0x4e4f534a and len(doc['meshes'])>=5
        page.locator('#morphClear').click()
        expect(page.locator('#realAvatarStage')).to_be_hidden()
        page.locator('#realAvatarFile').set_input_files({'name':'test-avatar.glb','mimeType':'model/gltf-binary','buffer':glb})
        expect(page.locator('#realAvatarStatus')).to_contain_text('GLB : rendu 3D',timeout=60000)
        expect(page.locator('#realAvatarStage canvas')).to_be_visible()
        page.locator('#realAvatarClear').click()
        expect(page.locator('#realAvatarStage')).to_be_hidden()
        # Deterministic generated motion fixture; validates actual GLB animation playback, not camera capture.
        fixture=page.evaluate("""async()=>{const {retargetAvatar}=await import('/niko-avatar.js');const {MotionTake,exportMotionGLB}=await import('/niko-motion-studio.js');const p=Array(33).fill(null),coords={0:[0,-.8,0],11:[.2,-.5,0],12:[-.2,-.5,0],13:[.5,-.5,0],14:[-.5,-.5,0],15:[.7,-.5,0],16:[-.7,-.5,0],23:[.12,0,0],24:[-.12,0,0],25:[.12,.4,0],26:[-.12,.4,0],27:[.12,.8,0],28:[-.12,.8,0]};for(const [i,[x,y,z]] of Object.entries(coords))p[i]={x,y,z,visibility:1};const t=new MotionTake();t.begin('robot');for(let i=0;i<11;i++){p[15]={x:.7-i*.02,y:-.5+i*.025,z:0,visibility:1};t.add(retargetAvatar(p),i*100);}t.stop();return Array.from(exportMotionGLB(t.data()));}""")
        page.locator('#realAvatarFile').set_input_files({'name':'motion-fixture.glb','mimeType':'model/gltf-binary','buffer':bytes(fixture)})
        expect(page.locator('#assetPlay')).to_be_enabled(timeout=60000)
        page.locator('#assetPlay').click()
        expect(page.locator('#assetPlay')).to_have_text('Pause')
        page.wait_for_function("Number(document.getElementById('assetSeek').value)>0")
        page.locator('#assetPlay').click()
        page.locator('#assetReset').click()
        expect(page.locator('#assetSeek')).to_have_value('0')
        page.locator('#realAvatarFile').set_input_files({'name':'invalid.glb','mimeType':'model/gltf-binary','buffer':b'invalid'})
        expect(page.locator('#realAvatarStatus')).to_contain_text('Import impossible')
        expect(page.locator('#realAvatarStage canvas')).to_be_visible()
        expect(page.locator('#assetPlay')).to_be_enabled()
        page.locator('#realAvatarClear').click()
        expect(page.locator('#assetPlay')).to_be_disabled()
        # RGB-D human twin: actual local PNG, measured-size geometry, calibrated skin, animated GLB round trip.
        twin=page.evaluate("""()=>{const c=document.createElement('canvas');c.width=c.height=64;const g=c.getContext('2d');g.fillStyle='#b78461';g.fillRect(0,0,64,64);g.fillStyle='#234d80';g.fillRect(0,32,64,32);return {schema:'niko-rgbd-bundle-v1',unit:'m',mesh:{vertices:[[-.65,0,-.2],[.65,0,-.2],[.65,1.8,-.2],[-.65,1.8,-.2],[-.65,0,.2],[.65,0,.2],[.65,1.8,.2],[-.65,1.8,.2]],faces:[[0,1,2],[0,2,3],[4,6,5],[4,7,6]]},texture:{names:['camera-1.png'],png:[c.toDataURL('image/png')],uv:[[0,0],[1,0],[1,1],[0,1],[0,0],[1,0],[1,1],[0,1]],faceMaterial:[0,0,0,0]},quality:{coverage:1,complete:true}}}""")
        page.locator('#twinConsent').check()
        page.locator('#twinScanFile').set_input_files({'name':'test-human.json','mimeType':'application/json','buffer':json.dumps(twin).encode()})
        expect(page.locator('#twinStatus')).to_contain_text('scan statique',timeout=60000)
        page.get_by_text('Calibration squelettique expérimentale',exact=True).click()
        page.locator('#twinEstimate').click()
        assert len(json.loads(page.locator('#twinJoints').input_value()))==15
        page.locator('#twinPreviewRig').click()
        expect(page.locator('#twinStatus')).to_contain_text('Squelette estimé visible')
        page.locator('#twinRigConfirmed').check()
        page.locator('#twinApplyRig').click()
        expect(page.locator('#twinStatus')).to_contain_text('Rig expérimental créé')
        page.locator('#twinExport').click()
        expect(page.locator('#twinDownload')).to_be_enabled(timeout=60000)
        with page.expect_download(timeout=30000) as info:
            page.locator('#twinDownload').click()
        assert info.value.suggested_filename=='niko-human-twin.glb'
        human=Path(info.value.path()).read_bytes()
        n=struct.unpack_from('<I',human,12)[0]
        doc=json.loads(human[20:20+n])
        assert len(doc['skins'][0]['joints'])==15
        assert {a['name'] for a in doc['animations']}=={'Idle','Walk','Run'}
        assert doc['images'] and all('uri' not in im for im in doc['images'])
        import base64
        playback=page.evaluate("""async raw=>{const T=await import('three');const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');const b=Uint8Array.from(atob(raw),c=>c.charCodeAt(0)),m=await new GLTFLoader().parseAsync(b.buffer,'');let skinned=null;m.scene.traverse(n=>{if(n.isSkinnedMesh)skinned=n;});const bone=skinned.skeleton.getBoneByName('leftHip'),before=bone.quaternion.clone(),mixer=new T.AnimationMixer(m.scene);mixer.clipAction(m.animations.find(c=>c.name==='Walk')).play();mixer.update(.25);return {changed:before.angleTo(bone.quaternion)>.05,skin:skinned.geometry.attributes.skinWeight.count,uv:skinned.geometry.attributes.uv.count};}""",base64.b64encode(human).decode())
        assert playback['changed'] and playback['skin']==playback['uv'],playback
        page.locator('#realAvatarClear').click()
        print('Human twin: measured RGB-D texture -> skin -> animated GLB -> actual bone playback OK (synthetic geometry)')
        # Actual glTF morph target import, manual test, and capability detection.
        expressive=page.evaluate("""async()=>{const T=await import('three');const {GLTFExporter}=await import('three/addons/exporters/GLTFExporter.js');const g=new T.BoxGeometry(1,1,1),p=g.attributes.position;const a=new Float32Array(p.array);for(let i=0;i<a.length;i+=3)a[i+1]*=1.2;g.morphAttributes.position=[new T.BufferAttribute(a,3)];const m=new T.Mesh(g,new T.MeshStandardMaterial({color:0x5588dd}));m.morphTargetDictionary={jawOpen:0};m.morphTargetInfluences=[0];return Array.from(new Uint8Array(await new GLTFExporter().parseAsync(m,{binary:true})));}""")
        page.locator('#realAvatarFile').set_input_files({'name':'expression.glb','mimeType':'model/gltf-binary','buffer':bytes(expressive)})
        expect(page.locator('#assetExpression')).to_be_enabled(timeout=60000)
        expect(page.locator('#assetExpressionStatus')).to_contain_text('jawOpen')
        page.locator('#assetExpression').fill('80')
        expect(page.locator('#assetExpression')).to_have_value('80')
        page.locator('#faceTakeRecord').click()
        page.locator('#assetExpression').fill('20')
        page.wait_for_timeout(150)
        page.locator('#assetExpression').fill('90')
        page.wait_for_timeout(200)
        page.locator('#faceTakeRecord').click()
        expect(page.locator('#faceTakeExport')).to_be_enabled()
        with page.expect_download() as info:
            page.locator('#faceTakeExport').click()
        take=Path(info.value.path()).read_bytes()
        data=json.loads(take)
        assert data['source']=='manual' and len(data['frames'])>=2
        assert max(f['values']['jawOpen'] for f in data['frames'])>=.8
        page.locator('#faceTakePlay').click()
        expect(page.locator('#faceTakePlay')).to_have_text('Rejouer',timeout=5000)
        with page.expect_download(timeout=60000) as info:
            page.locator('#faceTakeGLB').click()
        animated=Path(info.value.path()).read_bytes()
        n=struct.unpack_from('<I',animated,12)[0]
        j=json.loads(animated[20:20+n])
        assert j['animations'] and any(c['target']['path']=='weights' for c in j['animations'][0]['channels'])
        page.locator('#faceTakeClear').click()
        expect(page.locator('#faceTakeExport')).to_be_disabled()
        page.locator('#faceTakeImport').set_input_files({'name':'take.json','mimeType':'application/json','buffer':take})
        expect(page.locator('#faceTakeExport')).to_be_enabled()
        page.locator('#realAvatarClear').click()
        expect(page.locator('#assetExpression')).to_be_disabled()
        # Official public MediaPipe test portrait; never use a user's private photo.
        with urlopen('https://storage.googleapis.com/mediapipe-assets/portrait.jpg', timeout=30) as response:
            portrait=response.read(5*1024*1024)
        page.locator('#morphPhoto').set_input_files({'name':'portrait.jpg','mimeType':'image/jpeg','buffer':portrait})
        expect(page.locator('#morphStatus')).to_contain_text('Visage photographique 3D estimé',timeout=120000)
        with page.expect_download(timeout=60000) as info:
            page.locator('#morphExport').click()
        face=Path(info.value.path()).read_bytes()
        n,kind=struct.unpack_from('<II',face,12)
        doc=json.loads(face[20:20+n])
        assert doc.get('images') and doc.get('meshes'),doc.keys()
        # Feed a public portrait through an actual canvas-backed video stream. This tests live inference, not physical hardware.
        import base64
        page.evaluate("""async data=>{const img=new Image();img.src='data:image/jpeg;base64,'+data;await img.decode();const c=document.createElement('canvas');c.width=640;c.height=480;const g=c.getContext('2d');const paint=()=>{g.fillStyle='#777';g.fillRect(0,0,640,480);const s=Math.min(640/img.width,480/img.height);g.drawImage(img,(640-img.width*s)/2,(480-img.height*s)/2,img.width*s,img.height*s);};paint();const timer=setInterval(paint,80);const stream=c.captureStream(12);window.addEventListener('pagehide',()=>{clearInterval(timer);stream.getTracks().forEach(t=>t.stop());},{once:true});Object.defineProperty(navigator.mediaDevices,'getUserMedia',{configurable:true,value:async()=>stream});}""",base64.b64encode(portrait).decode())
        page.locator('#faceCamera').click()
        expect(page.locator('#backend')).to_have_text('Visage seul',timeout=15000)
        page.locator('#morphLive').check()
        expect(page.locator('#faceTracking')).to_contain_text('Visage détecté',timeout=60000)
        expect(page.locator('#morphStatus')).to_contain_text('identité de référence conservée',timeout=15000)
        page.locator('#faceCalibrate').click()
        expect(page.locator('#morphStatus')).to_contain_text('identité de référence conservée',timeout=15000)
        page.locator('#stop').click()
        expect(page.locator('#faceTracking')).to_have_text('Suivi arrêté')
        page.locator('#morphClear').click()
        expect(page.locator('#realAvatarStage')).to_be_hidden()
        assert not errors,errors
        browser.close()
    print('WebGL: prompt -> real render -> PNG -> GLB -> reimport: OK')
finally:
    server.shutdown();server.server_close()
