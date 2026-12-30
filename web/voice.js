(()=>{const el=(t,x)=>Object.assign(document.createElement(t),x),box=el("div"),open=el("button",{textContent:"🎙"});
open.style.cssText="position:fixed;bottom:150px;left:12px;z-index:998;font-size:22px;padding:10px;border-radius:50%";
box.style.cssText="position:fixed;inset:auto 8px 8px 8px;z-index:999;background:#1b1b1b;color:#eee;padding:12px;border-radius:12px;max-height:70vh;overflow:auto;display:none";
const lang=el("select");[["","Auto"],["en","English"],["ar","العربية"],["fa","دری"],["ps","پښتو"]].forEach(([v,n])=>lang.append(el("option",{value:v,textContent:n})));
const status=el("p",{textContent:"disconnected"}),level=el("meter",{max:.2}),said=el("p",{dir:"auto"}),answer=el("p",{dir:"auto"}),player=el("audio");
let ws,stream,ctx,rec,queue=[],live=false,busy=false,timer;
const show=t=>status.textContent=t;
function play(){if(!player.paused&&!player.ended)return;const n=queue.shift();if(n){show("speaking");player.src="data:audio/mpeg;base64,"+n;player.play().catch(()=>show("tap Talk to enable audio"))}else if(live&&!busy)listen()}
player.onended=play;
function listen(){if(!live||rec?.state==="recording")return;const chunks=[],a=ctx.createAnalyser();ctx.createMediaStreamSource(stream).connect(a);const buf=new Float32Array(a.fftSize);let heard=0,quiet=Date.now(),begin=Date.now();rec=new MediaRecorder(stream);rec.ondataavailable=e=>chunks.push(e.data);
rec.onstop=()=>{clearInterval(timer);a.disconnect();if(!heard||!live||ws.readyState!==1)return;busy=true;ws.send(new Blob(chunks))};rec.start();show("listening");
timer=setInterval(()=>{a.getFloatTimeDomainData(buf);const v=Math.sqrt(buf.reduce((s,x)=>s+x*x,0)/buf.length);level.value=v;if(v>.02){heard=1;quiet=Date.now()}if((heard&&Date.now()-quiet>1200)||Date.now()-begin>45000){rec.stop();if(!heard)stop("no speech; stopped")}},100)}
function stop(why){live=false;busy=false;queue=[];player.pause();clearInterval(timer);if(rec?.state==="recording")rec.stop();stream?.getTracks().forEach(t=>t.stop());ctx?.close().catch(()=>{});if(ws&&ws.readyState<2)ws.close();ws=null;show(why||"stopped")}
async function start(){stop("connecting");if(!navigator.mediaDevices||!window.MediaRecorder)return show("This browser does not support voice (HTTPS is required)");
try{stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true}})}catch(e){return show(e.name==="NotAllowedError"?"Microphone blocked: allow it in the browser's site settings":"No microphone available")}
ctx=new AudioContext();live=true;currentId=currentId||"voice-"+Date.now();
const sock=ws=new WebSocket(location.origin.replace("http","ws")+"/ws/voice");
sock.onopen=()=>sock.send(JSON.stringify({token,chat_id:currentId,model:"openai/gpt-4o-mini",language:lang.value}));
sock.onmessage=e=>{if(ws!==sock)return;const d=JSON.parse(e.data);if(d.type==="status"){if(d.state==="ready"){busy=false;listen()}else show(d.state)}if(d.type==="transcript")said.textContent=d.text;if(d.type==="reply")answer.textContent=d.text;if(d.type==="audio"){queue.push(d.data);play()}if(d.type==="done"){busy=false;loadChats();play()}if(d.type==="error"){busy=false;stop(d.detail)}};
sock.onclose=e=>{if(ws===sock)stop({4401:"Please sign in again",4403:"Voice is disabled or already open elsewhere",4408:"Session expired; tap Talk to reconnect"}[e.code]||"Connection lost; tap Talk to reconnect")}}
const b=(t,f)=>el("button",{textContent:t,onclick:f});
box.append(lang,b("Talk",start),b("Send now",()=>rec?.state==="recording"&&rec.stop()),b("Interrupt",()=>{queue=[];player.pause();if(ws?.readyState===1)ws.send("interrupt")}),b("Mute",e=>{player.muted=!player.muted;e.target.textContent=player.muted?"Unmute":"Mute"}),b("Stop",()=>stop()),b("✕",()=>{stop();box.style.display="none"}),status,level,said,answer);
open.onclick=()=>box.style.display="block";document.body.append(open,box)})();
