"""Advanced RAAD AI capabilities: file extraction, specialist agents and image generation."""
import os, base64, io, time, asyncio, logging, re
from collections import defaultdict, deque
from typing import Any, Literal, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from app.ai import ask_ai
from app.usage_tracking import record
from app.main import get_current_user, metered, save_image

logger = logging.getLogger("raad_ai.advanced")
router = APIRouter(prefix="/api", tags=["advanced"])

AGENTS = [
 {"id":"researcher","name":"څېړونکی","focus":"د موضوع څېړنه، سرچینې او شواهد"},
 {"id":"writer","name":"لیکوال","focus":"مسلکي لیکنه، تدوین او جوړښت"},
 {"id":"coder","name":"پروګرامر","focus":"کوډ، ډیبګ، معماري او ټېسټ"},
 {"id":"analyst","name":"تحلیلګر","focus":"د معلوماتو تحلیل، منطق او تصمیم"},
 {"id":"planner","name":"پلان جوړوونکی","focus":"مرحلې، اهداف او عملي پلان"},
 {"id":"teacher","name":"ښوونکی","focus":"ساده تدریس، مثالونه او تمرین"},
 {"id":"translator","name":"ژباړونکی","focus":"د معنا وفاداره، روانه ژباړه"},
 {"id":"critic","name":"منتقد","focus":"نقد، خطرونه، نیمګړتیاوې او اصلاح"},
 {"id":"creative","name":"نوښتګر","focus":"ایډیا، خلاقیت او بدیلونه"},
 {"id":"business","name":"سوداګریز مشاور","focus":"سوداګري، بازار او عملیاتي طرحه"},
 {"id":"security","name":"امنیتي متخصص","focus":"امنیتي ارزونه او دفاعي اصلاحات"},
 {"id":"coordinator","name":"همغږی کوونکی","focus":"د څو متخصصینو پایلې ترکیبول"},
]

class AgentRequest(BaseModel):
 task: str = Field(min_length=2, max_length=12000)
 agent_ids: list[str] = Field(default_factory=lambda:["researcher","analyst","critic"], max_length=4)
 model: str = Field(default="openai/gpt-4o-mini", max_length=150)
 parallel: bool = False
 auto: bool = False

@router.get("/agents")
def agents(user=Depends(get_current_user)):
 return {"agents":AGENTS, "multi_agent_enabled":True}

@router.post("/agents/run")
async def run_agents(req: AgentRequest, user=Depends(metered)):
    chosen = []
    for agent_id in dict.fromkeys(req.agent_ids):
        agent = next((a for a in AGENTS if a["id"] == agent_id), None)
        if not agent:
            raise HTTPException(400, f"Unknown agent: {agent_id}")
        chosen.append(agent)
    if not chosen:
        raise HTTPException(400, "Select at least one agent")

    async def ask(system, content):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        for attempt in (1, 2):
            try:
                return await asyncio.wait_for(ask_ai(messages, req.model), 120)
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(1)

    if req.auto:
        try:
            reply = await ask("Pick 1 to 4 specialists for the task. Reply only with their ids, comma separated. "
                              "Ids: " + ", ".join(a["id"] for a in AGENTS), req.task)
            words = re.findall(r"[a-z]+", reply.lower())
            picked = [a for a in AGENTS if a["id"] in words][:4]
            chosen = picked or chosen
        except Exception:
            logger.exception("Agent selection failed; using the requested agents")

    async def one(agent, previous=""):
        system = ("You are a specialist agent in RAAD AI. Work only within your specialty. Be truthful, "
                  "state uncertainty, never fabricate citations. Reply in the user's language.\n"
                  f"Specialist: {agent['name']} ({agent['focus']})")
        item = {"agent_id": agent["id"], "name": agent["name"]}
        try:
            content = req.task + (f"\n\nEarlier findings to review:\n{previous}" if previous else "")
            return {**item, "status": "completed", "result": await ask(system, content)}
        except Exception:
            logger.exception("Agent %s failed", agent["id"])
            return {**item, "status": "failed", "result": ""}

    if req.parallel:
        results = list(await asyncio.gather(*(one(a) for a in chosen)))
    else:
        results = []
        for agent in chosen:
            results.append(await one(agent, "\n".join(r["result"][:5000] for r in results)))
    done = [r for r in results if r["status"] == "completed"]
    if not done:
        raise HTTPException(502, "All agents failed")
    final = done[-1]["result"]
    if len(done) > 1:
        try:
            final = await ask("You are the coordinator. Merge the findings into one answer, resolve "
                              "contradictions, list limitations. Reply in the user's language.",
                              req.task + "\n\n" + "\n\n".join(f"[{r['agent_id']}] {r['result'][:5000]}" for r in done))
        except Exception:
            logger.exception("Synthesis failed")
    return {"task": req.task, "results": results, "completed_agents": len(done), "final": final}

@router.post("/vision/analyze")
async def analyze_image(file: UploadFile = File(...), question: str = Form("Describe this image."),
                        model: str = Form("openai/gpt-4o-mini"), user=Depends(metered)):
    data = await file.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(413, "Image exceeds 8 MB limit")
    if data.startswith(b"\x89PNG"): mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"): mime = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP": mime = "image/webp"
    else: raise HTTPException(415, "Only PNG, JPG and WEBP images are supported")
    url = f"data:{mime};base64," + base64.b64encode(data).decode()
    content = [{"type": "text", "text": question[:4000]}, {"type": "image_url", "image_url": {"url": url}}]
    try:
        return {"answer": await ask_ai([{"role": "user", "content": content}], model[:150])}
    except Exception:
        logger.exception("Vision failed")
        raise HTTPException(502, "Vision provider failed")

@router.post("/files/extract")
async def extract_file(file: UploadFile=File(...), user=Depends(get_current_user)):
 name=(file.filename or "upload").lower()
 data=await file.read(15*1024*1024+1)
 if len(data)>15*1024*1024: raise HTTPException(413,"File exceeds 15 MB limit")
 from app import worker
 if name.endswith(('.pdf','.docx','.xlsx','.png','.jpg','.jpeg','.webp')) and worker.offload():
  return await asyncio.to_thread(worker.read_in_worker,file.filename,data)
 text=""
 try:
  if name.endswith(".txt") or name.endswith(".md") or name.endswith(".csv") or (file.content_type or "").startswith("text/"):
   text=data.decode("utf-8-sig",errors="replace")
  elif name.endswith(('.json','.xml','.html','.htm')):
   text=data.decode("utf-8-sig",errors="replace")
  elif name.endswith(".pdf"):
   from app.ocr import pdf_text
   text=await asyncio.to_thread(pdf_text,data)
  elif name.endswith(".docx"):
   from docx import Document
   doc=Document(io.BytesIO(data)); text="\n".join(p.text for p in doc.paragraphs)
  elif name.endswith(".xlsx"):
   from openpyxl import load_workbook
   wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
   text="\n".join(f"[{ws.title}]\n"+"\n".join("\t".join(str(c or "") for c in row) for row in ws.iter_rows(values_only=True)) for ws in wb.worksheets)
  elif name.endswith(('.png','.jpg','.jpeg','.webp')):
   from app.ocr import ocr_image
   text=await asyncio.to_thread(ocr_image,data)
   return {"filename":file.filename,"type":"image","size_bytes":len(data),"text":text[:100000],"truncated":len(text)>100000,"message":"Image uploaded. Visual understanding depends on selected multimodal model; use image input support."}
  else: raise HTTPException(415,"Supported file types: TXT, MD, CSV, JSON, XML, HTML, PDF, DOCX, XLSX, JPG, PNG, WEBP")
 except HTTPException: raise
 except Exception:
  logger.exception("File extraction failed"); raise HTTPException(422,"Could not extract file")
 return {"filename":file.filename,"type":"document","size_bytes":len(data),"text":text[:100000],"truncated":len(text)>100000}

class ImageRequest(BaseModel):
 aspect_ratio: Optional[Literal["1:1","16:9","9:16","4:3","3:4"]]=None
 image_size: Optional[Literal["1K","2K"]]=None
 prompt: str=Field(min_length=3,max_length=4000)

@router.post("/images/generate")
async def generate_image(req:ImageRequest,user=Depends(metered)):
 from app.providers import free_only
 if free_only(): raise HTTPException(503,"Image generation is disabled in free-only mode; no paid image API will be called.")
 key=os.getenv("OPENROUTER_API_KEY","").strip()
 model=os.getenv("IMAGE_MODEL","").strip()
 if not model: raise HTTPException(503,"Set IMAGE_MODEL to an image-generation model")
 if not key: raise HTTPException(503,"Image generation requires OPENROUTER_API_KEY")
 payload={"model":model,"messages":[{"role":"user","content":req.prompt}],"modalities":["image","text"]}
 config={k:val for k,val in (("aspect_ratio",req.aspect_ratio),("image_size",req.image_size)) if val}
 if config: payload["image_config"]=config
 try:
  async with httpx.AsyncClient(timeout=180) as client:
   r=await client.post("https://openrouter.ai/api/v1/chat/completions",headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},json=payload)
  if not r.is_success: raise HTTPException(502,f"Image provider error (HTTP {r.status_code})")
  data=r.json(); record(model,data.get('usage')); msg=data.get("choices", [{}])[0].get("message",{})
  images=msg.get("images") or []
  if not images: raise HTTPException(502,"Selected model did not return image output; configure IMAGE_MODEL to a supported image-generation model")
  first=images[0]
  url=first.get("image_url",{}).get("url") or first.get("url")
  if url:
   try: save_image(user.id,req.prompt,model,url)
   except Exception: logger.exception("Could not save image history")
  return {"model":model,"image_url":url,"images":images,"text":msg.get("content")}
 except HTTPException: raise
 except Exception:
  logger.exception("Image generation failed"); raise HTTPException(502,"Image generation failed")
