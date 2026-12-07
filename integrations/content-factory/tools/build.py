"""Собирает процессы n8n пакета moonra из рабочих процессов завода.

    python3 tools/build.py

Вход:  n8n/base/studio_workflows_v1.json — процессы завода на 03.12.2026 (P1, P2, P3, W99).
Выход: n8n/moonra_workflows.json — изменённые P1 и P2 и новые P4 и P5.

P1 Ежедневная партия: сначала строки контент-плана на сегодня (moonra_plan), потом свободные темы.
P2 Ролик: умеет брать готовые кадры (картинки комнат с платформы), язык субтитров из сценария,
   ролики заказчиков по дизайну принимаются сразу (настройка platform_design_auto_approve).
P4 Сценарий для заказа платформы: бриф → сценарий (OpenRouter, через стоп-кран) → P2.
P5 API для платформы: POST /webhook/moonra/jobs — заказ, GET /webhook/moonra/jobs?id= — статус.
P6 Публикация: каждые 10 минут выкладывает принятые ролики контент-плана в их время в Telegram, VK, YouTube, Instagram.
"""

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "n8n" / "base" / "studio_workflows_v1.json"
OUT = ROOT / "n8n" / "moonra_workflows.json"

PG = {"postgres": {"id": "pgstudiodb000001", "name": "Studio DB"}}
TG = {"telegramApi": {"id": "hMvO0vSrVO5R70Y6", "name": "Telegram account"}}
OR = {"openRouterApi": {"id": "z4B8TUuFikl1Ko1T", "name": "OpenRouter"}}
LLM_MODEL = "google/gemini-3.8-flash"
SETTINGS = {"executionOrder": "v1", "timezone": "Europe/Moscow", "errorWorkflow": "w99studioerror01"}

# Общие правила сценариста (их же видит P4). В выражениях n8n нельзя писать }} подряд,
# поэтому промпты лежат в Code-узлах, а не в {{ }}.
RULES = (
    "Правила рекламы (закон о рекламе): не писать «лучшая цена», «самый», «№1», «лучший», "
    "«скидка», «акция», «гарантируем», не обещать сроки и экономию в процентах, не выдумывать "
    "отзывы, кейсы, число объектов и любые цифры, которых нет в задании. "
    "Кадры: фотореалистичные интерьеры, ремонт, инструменты, материалы; без лиц людей, без "
    "текста, букв и логотипов в кадре."
)


def code(name: str, js: str, pos: list[int]) -> dict:
    return {
        "parameters": {"mode": "runOnceForAllItems", "jsCode": js},
        "name": name,
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": pos,
    }


def pg(name: str, query: str, pos: list[int], params: str | None = None) -> dict:
    options: dict = {}
    if params:
        options["queryReplacement"] = params
    return {
        "parameters": {"operation": "executeQuery", "query": query, "options": options},
        "name": name,
        "type": "n8n-nodes-base.postgres",
        "typeVersion": 2.5,
        "position": pos,
        "credentials": PG,
    }


def tg(name: str, text: str, pos: list[int]) -> dict:
    return {
        "parameters": {
            "chatId": "={{ $env.STUDIO_TELEGRAM_ADMIN_CHAT_ID }}",
            "text": text,
            "additionalFields": {"appendAttribution": False},
        },
        "name": name,
        "type": "n8n-nodes-base.telegram",
        "typeVersion": 1.2,
        "position": pos,
        "credentials": TG,
    }


def if_true(name: str, expr: str, pos: list[int]) -> dict:
    return {
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose"},
                "conditions": [
                    {
                        "id": "c1",
                        "leftValue": expr,
                        "rightValue": True,
                        "operator": {"type": "boolean", "operation": "true", "singleValue": True},
                    }
                ],
                "combinator": "and",
            },
            "options": {},
        },
        "name": name,
        "type": "n8n-nodes-base.if",
        "typeVersion": 2,
        "position": pos,
    }


def llm(name: str, pos: list[int]) -> dict:
    """Запрос к OpenRouter: тело готовит предыдущий Code-узел в поле llm_body."""
    return {
        "parameters": {
            "method": "POST",
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify($json.llm_body) }}",
            "options": {"timeout": 180000},
            "authentication": "predefinedCredentialType",
            "nodeCredentialType": "openRouterApi",
        },
        "name": name,
        "type": "n8n-nodes-base.httpRequest",
        "typeVersion": 4.2,
        "position": pos,
        "credentials": OR,
    }


def run_p2(name: str, pos: list[int], wait: bool) -> dict:
    return {
        "parameters": {
            "source": "database",
            "workflowId": {"__rl": True, "value": "p2studiovideo001", "mode": "id"},
            "mode": "each",
            "options": {"waitForSubWorkflow": wait},
        },
        "name": name,
        "type": "n8n-nodes-base.executeWorkflow",
        "typeVersion": 1.2,
        "position": pos,
    }


def link(*names: str) -> dict:
    """Цепочка узлов: каждый в следующий по первому выходу."""
    return {a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(names, names[1:])}


def node(wf: dict, name: str) -> dict:
    return next(n for n in wf["nodes"] if n["name"] == name)


# ---------------------------------------------------------------- P1


def p1(base: dict) -> dict:
    wf = copy.deepcopy(base)
    # Заказы платформы, застрявшие до сценария (например, OpenRouter не ответил), — «не получился».
    cl = node(wf, "Cleanup stale")["parameters"]
    old_f = "f AS (UPDATE projects SET status='failed' WHERE status='generating' AND updated_at < NOW() - INTERVAL '1 hour' RETURNING id)"
    assert old_f in cl["query"]
    cl["query"] = cl["query"].replace(
        old_f,
        "f AS (UPDATE projects SET status='failed' WHERE (status='generating' OR (status='proposed' AND source='platform'))"
        " AND updated_at < NOW() - INTERVAL '1 hour' RETURNING id)",
    )
    node(wf, "Settings")["parameters"]["query"] = (
        "SELECT setting_num('videos_per_day')::int AS n,"
        " (SELECT COALESCE(json_agg(title),'[]') FROM (SELECT title FROM projects ORDER BY created_at DESC LIMIT 60) t) AS recent,"
        " to_char(NOW() AT TIME ZONE 'Europe/Moscow','YYYY-MM-DD\"T\"HH24MI') AS run,"
        " (SELECT COALESCE(json_agg(row_to_json(pl) ORDER BY pl.slot),'[]') FROM (SELECT id, slot, rubric, goal, title, hook, cta, cta_code, language, audience, plot, voiceover"
        "   FROM moonra_plan WHERE plan_date = (NOW() AT TIME ZONE 'Europe/Moscow')::date AND project_id IS NULL ORDER BY slot) pl) AS plan,"
        " (SELECT value FROM settings WHERE key='moonra_brand') AS brand,"
        " COALESCE((SELECT value FROM settings WHERE key='moonra_utm_campaign'),'moonra') AS utm"
    )
    # Сколько роликов: не меньше, чем строк плана на сегодня.
    node(wf, "Reserve LLM SQL")["parameters"]["jsCode"] = (
        "const s=$input.first().json; const plan=(typeof s.plan==='string'?JSON.parse(s.plan):s.plan)||[];\n"
        "const n=Math.max(plan.length,Math.max(1,Math.min(10,s.n||2)));\n"
        "return [{json:{n, plan, brand:s.brand||'', utm:s.utm, recent:s.recent, run:s.run, sql:`SELECT * FROM budget_reserve('topics:${s.run}', NULL, NULL, 'openrouter', "
        f"'{LLM_MODEL}', 'llm_script', (SELECT est_cost_usd*${{n}} FROM price_list WHERE provider='openrouter' AND model='{LLM_MODEL}' AND operation='llm_script'))`}}}}];"
    )
    # Промпт собирается в отдельном Code-узле.
    prompt = code(
        "Prompt",
        "const a=$('Reserve LLM SQL').first().json; const plan=a.plan||[];\n"
        "const sys=`Ты сценарист коротких вертикальных роликов для TikTok, Reels, Shorts и Telegram. Ролики делаем для бренда moonra.\\n\\nО moonra:\\n${a.brand}\\n\\n"
        + RULES
        + "\\n\\nВерни ТОЛЬКО JSON {\"videos\":[...]} ровно с N объектами. Каждый: {\"plan_id\": id строки плана или null, \"title\": заголовок до 60 символов, \"caption\": подпись к публикации 1-2 предложения, \"hashtags\": 4-6 хештегов через пробел, \"narration\": закадровый текст 40-55 слов (~20 секунд), живой, без эмодзи и хештегов, \"scenes\": ровно 4 объекта {\"image_prompt\": английский промпт фотореалистичного кадра, vertical 9:16, photorealistic, natural light, no text, no people faces; все 4 сцены в одном стиле одной квартиры, \"motion_prompt\": английский короткий промпт плавного движения камеры} }.`;\n"
        "let user='N = '+a.n+'.';\n"
        "if(plan.length){user+='\\n\\nПервые '+plan.length+' ролика — строго по строкам контент-плана, в том же порядке. Для каждого: plan_id = id строки; тема = title; первая фраза narration = hook дословно или очень близко; последняя фраза narration = cta дословно; caption начинается с cta. Язык ролика = language. Рубрика и аудитория подсказывают тон: заказчики — спокойствие и контроль, строители — бесплатные инструменты и защита актом, риэлторы — польза для показов и вознаграждение, приёмщики — работа на выездах. Если в строке есть plot (кадры через «/») — 4 сцены строго по нему, без лиц людей. Если есть voiceover — это основа narration: сохрани смысл и факты, сократи до 40-55 слов, не добавляй новых обещаний и цифр.\\nСтроки плана: '+JSON.stringify(plan.map(p=>({id:p.id,rubric:p.rubric,goal:p.goal,audience:p.audience,title:p.title,hook:p.hook,plot:p.plot,voiceover:p.voiceover,cta:p.cta,language:p.language})));}\n"
        "if(a.n>plan.length){user+='\\n\\nОстальные '+(a.n-plan.length)+' — свободные темы на русском (plan_id = null): советы, ошибки ремонта, до/после, материалы, планировка, бюджетные решения. Последняя фраза: «Рассчитайте ремонт бесплатно на moonra.pro». Недавние темы (не повторять): '+JSON.stringify(a.recent);}\n"
        f"return [{{json:{{llm_body:{{model:'{LLM_MODEL}',response_format:{{type:'json_object'}},messages:[{{role:'system',content:sys}},{{role:'user',content:user}}]}}}}}}];",
        [1650, -200],
    )
    llm_node = node(wf, "LLM scripts")
    llm_node["parameters"]["jsonBody"] = "={{ JSON.stringify($json.llm_body) }}"
    wf["nodes"].append(prompt)
    wf["connections"]["LLM budget OK?"] = {
        "main": [[{"node": "Prompt", "type": "main", "index": 0}], [{"node": "Alert LLM budget", "type": "main", "index": 0}]]
    }
    wf["connections"]["Prompt"] = {"main": [[{"node": "LLM scripts", "type": "main", "index": 0}]]}

    # Проекты: у роликов из плана — бриф с призывом и ссылкой, отметка в moonra_plan.
    node(wf, "Projects SQL")["parameters"]["jsCode"] = (
        "const q=(v)=>{const s=String(v??'');const t='$z'+Math.random().toString(36).slice(2,8)+'$';return t+s+t;};\n"
        "const raw=$input.first().json.choices[0].message.content;\n"
        "const v=JSON.parse(raw.replace(/^```json\\s*|```$/g,'')).videos||[];\n"
        "const a=$('Reserve LLM SQL').first().json; const plan=a.plan||[]; const byId={}; plan.forEach(p=>byId[p.id]=p);\n"
        "const res=$('Reserve LLM').first().json.reservation_id;\n"
        "const ok=v.filter(x=>x&&x.title&&x.narration&&Array.isArray(x.scenes)&&x.scenes.length>=4);\n"
        "if(!ok.length) throw new Error('LLM не вернул валидных сценариев');\n"
        "const used=new Set();\n"
        "const pathFor=(p)=>p.cta_code==='P1'?'builders/':(['P2','P3'].includes(p.cta_code)?'partners/':'');\n"
        "const rows=ok.map(x=>{let p=byId[parseInt(x.plan_id)]; if(p&&used.has(p.id)) p=null; if(p) used.add(p.id);\n"
        " const lang=p?(p.language||'ru'):'ru';\n"
        " const brief=p?{plan_id:p.id, slot:p.slot, rubric:p.rubric, goal:p.goal, cta:p.cta, link:'moonra.pro/'+pathFor(p)+'?utm_source={площадка}&utm_medium=social&utm_campaign='+a.utm}:null;\n"
        " const caption=p&&!String(x.caption||'').startsWith(p.cta)?p.cta+'\\n\\n'+(x.caption||''):x.caption;\n"
        " return `(${q(x.title.slice(0,250))}, ${q(caption)}, ${q(x.hashtags)}, ${q(JSON.stringify({narration:x.narration,scenes:x.scenes.slice(0,4),voice:'Rachel',lang}))}, 'ready', date_trunc('week', NOW())::date, ${p?\"'ad'\":\"'overview'\"}, ${q(lang)}, ${p?p.id:'NULL'}, ${brief?q(JSON.stringify(brief))+'::jsonb':'NULL'})`;}).join(',');\n"
        "return [{json:{sql_commit:`SELECT budget_commit(${res}) AS committed`, sql:`WITH ins AS (INSERT INTO projects (title, caption, hashtags, script_text, status, week_plan, content_mode, lang, plan_id, brief) VALUES ${rows} RETURNING id, title, plan_id),"
        " upd AS (UPDATE moonra_plan m SET project_id=ins.id FROM ins WHERE m.id=ins.plan_id RETURNING m.id)"
        " SELECT ins.id AS project_id, ins.title, (SELECT count(*) FROM upd) AS planned FROM ins`}}];"
    )
    node(wf, "Итог")["parameters"]["text"] = (
        "=🎬 Утренняя партия готова: {{ $('Create projects').all().length }} ролик(ов) ждут приёмки выше"
        "{{ $('Create projects').first().json.planned > 0 ? ', из них по контент-плану moonra: ' + $('Create projects').first().json.planned : '' }}."
    )
    wf["name"] = "P1 Ежедневная партия роликов"
    return wf


# Сборка ролика в NCA: формат, логотип, заставка, звук (голос или тихая дорожка) и SRT без голоса.
COMPOSE = r"""const c=$('Collect').first().json; const p=$('Load project').first().json; const s=JSON.parse(p.script_text||'{}');
const a=$('Args').first().json; const voice=!!s.voice;
const audio=voice?($input.first().json.audio?.url||$input.first().json.audio_url):null;
if(voice&&!audio) throw new Error('Нет url аудио');
const h=s.fmt==='h'; const W=h?1920:1080, H=h?1080:1920; const ok=u=>typeof u==='string'&&u.startsWith('https://');
let br=s.brand||null; if(!br&&p.source!=='platform'){try{br=JSON.parse(p.brand_default||'null');}catch(e){br=null;}}
const logo=br&&ok(br.logo)?br.logo:null; const end=br&&!br.small?(h?br.end_h:br.end_v):null;
const n=c.videos.length; const inputs=c.videos.map(u=>({file_url:u})); let k=n; let f='';
// Длина ролика задаётся точно (кадр по 5 с, заставка 2,5 с): -shortest в ffmpeg с filter_complex ненадёжен.
// Стоп-кадр (экран платформы) — плавное приближение zoompan с запасом разрешения, без обрезки краёв.
const ENDS=2.5; const stills=c.stills||[]; const durs=c.videos.map((_,i)=>Number((c.durs||[])[i])||5);
for(let i=0;i<n;i++){ const d=durs[i];
 if(stills[i]) f+=`[${i}:v]scale=${2*W}:${2*H}:force_original_aspect_ratio=decrease,pad=${2*W}:${2*H}:(ow-iw)/2:(oh-ih)/2:color=0xEFECE4,setsar=1,zoompan=z='min(zoom+0.0004,1.05)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=${Math.round(d*30)}:s=${W}x${H}:fps=30,trim=duration=${d},setpts=PTS-STARTPTS,format=yuv420p[v${i}];`;
 else f+=`[${i}:v]scale=${W}:${H}:force_original_aspect_ratio=increase,crop=${W}:${H},setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=${d},trim=duration=${d},setpts=PTS-STARTPTS,format=yuv420p[v${i}];`;}
const body_len=durs.reduce((a,b)=>a+b,0);
f+=c.videos.map((_,i)=>`[v${i}]`).join('')+`concat=n=${n}:v=1:a=0[vm];`;
let last='vm';
if(logo){inputs.push({file_url:logo, options:[{option:'-loop',argument:'1'}]}); const li=k++; const lw=Math.round(W*(br.small?0.2:0.3)); const m=Math.round(H*(h?0.05:0.06));
 f+=`[${li}:v]scale=${lw}:-1,format=rgba,colorchannelmixer=aa=${br.small?0.7:0.9}[lg];[vm][lg]overlay=x=W-w-${Math.round(W*0.05)}:y=${m}:shortest=1,format=yuv420p[vl];`; last='vl';}
if(ok(end)){inputs.push({file_url:end, options:[{option:'-loop',argument:'1'},{option:'-t',argument:String(ENDS)}]}); const ei=k++;
 f+=`[${ei}:v]scale=${W}:${H},setsar=1,fps=30,trim=duration=${ENDS},setpts=PTS-STARTPTS,format=yuv420p[ve];[${last}][ve]concat=n=2:v=1:a=0[v];`;} else f+=`[${last}]null[v];`;
const total=body_len+(ok(end)?ENDS:0);
if(voice){inputs.push({file_url:audio}); f+=`[${k}:a]apad,atrim=0:${total}[a]`; k++;} else f+=`anullsrc=r=44100:cl=stereo,atrim=0:${total}[a]`;
let srt=null;
if(!voice&&s.narration){const words=String(s.narration).replace(/\s+/g,' ').trim().split(' '); const parts=[]; let cur=[];
 for(const w of words){cur.push(w); if(cur.length>=6||/[.!?…]$/.test(w)){parts.push(cur.join(' ')); cur=[];}} if(cur.length) parts.push(cur.join(' '));
 const step=body_len/Math.max(parts.length,1);
 const t=x=>{const ms=Math.round(x*1000); const hh=String(Math.floor(ms/3600000)).padStart(2,'0'); const mm=String(Math.floor(ms/60000)%60).padStart(2,'0'); const ss=String(Math.floor(ms/1000)%60).padStart(2,'0'); return `${hh}:${mm}:${ss},${String(ms%1000).padStart(3,'0')}`;};
 srt=parts.map((x,i)=>`${i+1}\n${t(i*step)} --> ${t((i+1)*step-0.05)}\n${x}\n`).join('\n');}
return [{json:{audio, srt, font_size:h?48:64, body:{inputs, filters:[{filter:f}],
 outputs:[{options:[{option:'-map',argument:'[v]'},{option:'-map',argument:'[a]'},{option:'-c:v',argument:'libx264'},{option:'-preset',argument:'veryfast'},{option:'-crf',argument:'23'},{option:'-pix_fmt',argument:'yuv420p'},{option:'-c:a',argument:'aac'},{option:'-movflags',argument:'+faststart'}]}],
 id:a.pid+'-'+a.att}}}];"""


# ---------------------------------------------------------------- P2


def p2(base: dict) -> dict:
    wf = copy.deepcopy(base)
    node(wf, "Args")["parameters"]["jsCode"] = (
        "const j=$input.first().json; if(!j.project_id) throw new Error('нет project_id');\n"
        "const pid=String(j.project_id).replace(/[^0-9a-f-]/gi,''); const att=parseInt(j.attempt||1);\n"
        "return [{json:{pid,att,sql:`UPDATE projects SET status='generating' WHERE id='${pid}' RETURNING id,title,script_text,caption,hashtags,source,content_mode,lang,brief,(SELECT value FROM settings WHERE key='moonra_brand_assets') AS brand_default`}}];"
    )
    # Свои кадры (картинки комнат с платформы) — без оплаты генерации картинок.
    node(wf, "Reserve SQL")["parameters"]["jsCode"] = (
        "const a=$('Args').first().json; const p=$('Load project').first().json; const s=JSON.parse(p.script_text||'{}');\n"
        "const https=x=>typeof x.image_url==='string'&&x.image_url.startsWith('https://');\n"
        # Стоп-кадры (экраны платформы, до 12 штук): без генерации картинок и видео, только приближение в ffmpeg.
        "const still=(s.scenes||[]).length>0 && (s.scenes||[]).slice(0,12).every(x=>x.still&&https(x));\n"
        "const own=still || ((s.scenes||[]).slice(0,4).length>0 && (s.scenes||[]).slice(0,4).every(https));\n"
        "const img=own?[]:[1,2,3,4].map(i=>`('img${i}','fal','fal-ai/flux/schnell','image')`);\n"
        "const vid=still?[]:[1,2,3,4].map(i=>`('vid${i}','fal','minimax/h3-max-turbo/image-to-video','video_5s')`);\n"
        "const tts=s.voice?[`('tts','fal','fal-ai/elevenlabs/tts/turbo-v2.5','tts')`]:[];\n"
        "const ops=[...img, ...vid, ...tts].join(',');\n"
        "if(!ops) return [{json:{own, still, sql:`SELECT true AS all_ok, '[]'::json AS ids, NULL::text AS reasons, 0 AS project_used`}}];\n"
        "return [{json:{own, still, sql:`WITH r AS (SELECT o.k, b.* FROM (VALUES ${ops}) o(k,prov,model,op)\n"
        " CROSS JOIN LATERAL budget_reserve('${a.pid}:'||${a.att}||':'||o.k, '${a.pid}'::uuid, NULL, o.prov, o.model, o.op, NULL) b)\n"
        " SELECT bool_and(ok) AS all_ok, COALESCE(json_agg(reservation_id) FILTER (WHERE ok),'[]') AS ids,\n"
        "        string_agg(DISTINCT reason, '; ') FILTER (WHERE NOT ok) AS reasons, max(project_used) AS project_used FROM r`}}];"
    )
    node(wf, "Scenes")["parameters"]["jsCode"] = (
        "const p=$('Load project').first().json; const s=JSON.parse(p.script_text);\n"
        "const still=!!$('Reserve SQL').first().json.still;\n"
        "return s.scenes.slice(0,still?12:4).map((x,i)=>({json:{i, image_prompt:x.image_prompt||'', motion_prompt:x.motion_prompt||'', image_url:x.image_url||null,\n"
        " still, dur:still?Math.min(10,Math.max(2,Number(x.dur)||5)):5}}));"
    )
    own_if = if_true("Свои кадры?", "={{ $('Reserve SQL').first().json.own }}", [2420, 200])
    wf["nodes"].append(own_if)
    # Стоп-кадры сразу идут на сборку: ни картинок, ни видео заказывать не нужно.
    wf["nodes"].append(if_true("Стоп-кадры?", "={{ !!$('Reserve SQL').first().json.still }}", [2300, 350]))
    wf["connections"]["Scenes"] = {"main": [[{"node": "Стоп-кадры?", "type": "main", "index": 0}]]}
    wf["connections"]["Стоп-кадры?"] = {
        "main": [[{"node": "Collect", "type": "main", "index": 0}], [{"node": "Свои кадры?", "type": "main", "index": 0}]]
    }
    wf["connections"]["Свои кадры?"] = {
        "main": [[{"node": "Video", "type": "main", "index": 0}], [{"node": "Image", "type": "main", "index": 0}]]
    }
    # Лимит запросов fal («too many requests»), когда несколько роликов делаются одновременно:
    # повтор до 5 раз с паузой 5 с, картинки — по одной с паузой.
    for name in ("Image", "Video", "TTS"):
        n = node(wf, name)
        n.update(retryOnFail=True, maxTries=5, waitBetweenTries=5000)
    node(wf, "Image")["parameters"]["options"]["batching"] = {"batch": {"batchSize": 1, "batchInterval": 1500}}
    # Субтитры на языке сценария.
    # Без озвучки — субтитры из текста сценария (SRT), с озвучкой — распознавание голоса.
    cap = node(wf, "Captions")["parameters"]
    assert "style:'highlight'" in cap["jsonBody"]
    cap["jsonBody"] = (
        "={{ JSON.stringify(Object.assign({video_url:$json.raw,"
        " language:(JSON.parse($('Load project').first().json.script_text).lang||'ru'),"
        " settings:Object.assign({font_family:'Arial', bold:true, line_color:'#FFFFFF', outline_color:'#000000',"
        " outline_width:4, position:'bottom_center', font_size:$('Compose body').first().json.font_size},"
        " $('Compose body').first().json.srt ? {style:'classic'} : {style:'highlight', max_words_per_line:3, word_color:'#FFE14D'}),"
        " id:$('Compose body').first().json.body.id+'-cap'},"
        " $('Compose body').first().json.srt ? {captions:$('Compose body').first().json.srt} : {})) }}"
    )
    # Картинки в формате ролика: вертикальный 9:16 или горизонтальный 16:9.
    img = node(wf, "Image")["parameters"]
    assert "image_size:'portrait_16_9'" in img["jsonBody"]
    img["jsonBody"] = img["jsonBody"].replace(
        "image_size:'portrait_16_9'",
        "image_size:(JSON.parse($('Load project').first().json.script_text).fmt==='h'?'landscape_16_9':'portrait_16_9')",
    )
    # Озвучка по выбору: без неё TTS пропускаем.
    node(wf, "Collect")["parameters"]["jsCode"] = (
        "const items=$input.all(); const stills=items.map(it=>!!it.json.still);\n"
        "const vids=items.map(it=>it.json.still?it.json.image_url:(it.json.video?.url||it.json.video_url||(it.json.videos&&it.json.videos[0]?.url)));\n"
        "if(vids.some(v=>!v)) throw new Error('Нет url видео: '+JSON.stringify($input.first().json).slice(0,400));\n"
        "const p=$('Load project').first().json; const s=JSON.parse(p.script_text);\n"
        "return [{json:{videos:vids, stills, durs:items.map(it=>it.json.still?it.json.dur:5), narration:s.narration, voice:s.voice||null}}];"
    )
    wf["nodes"].append(if_true("Озвучка?", "={{ !!$json.voice }}", [3300, 0]))
    wf["connections"]["Collect"] = {"main": [[{"node": "Озвучка?", "type": "main", "index": 0}]]}
    wf["connections"]["Озвучка?"] = {
        "main": [[{"node": "TTS", "type": "main", "index": 0}], [{"node": "Compose body", "type": "main", "index": 0}]]
    }
    # Сборка: формат кадра, логотип в углу, финальная заставка с логотипом и moonra.pro.
    node(wf, "Compose body")["parameters"]["jsCode"] = COMPOSE
    # Ролики заказчиков по дизайну: сразу «принят» (если так в настройках). Реклама — на приёмку.
    fu = node(wf, "Final URL")["parameters"]
    old = "sql:`UPDATE projects SET status='review', needs_human=true,"
    assert old in fu["jsCode"]
    fu["jsCode"] = fu["jsCode"].replace(
        old,
        "auto:(p.source==='platform'&&p.content_mode!=='ad'), source:p.source, brief:(typeof p.brief==='string'?JSON.parse(p.brief||'null'):p.brief),\n"
        " sql:`UPDATE projects SET status=CASE WHEN source='platform' AND content_mode<>'ad' AND COALESCE(setting_num('platform_design_auto_approve'),1)=1 THEN 'approved' ELSE 'review' END,"
        " approved_at=CASE WHEN source='platform' AND content_mode<>'ad' AND COALESCE(setting_num('platform_design_auto_approve'),1)=1 THEN NOW() ELSE approved_at END, needs_human=true,",
    ).replace("RETURNING total_cost_usd`", "RETURNING total_cost_usd, status`")
    # Без озвучки аудиофайла нет.
    old_audio = "audio_url='${String(audio).replace(/'/g,\"\")}'"
    assert old_audio in fu["jsCode"]
    fu["jsCode"] = fu["jsCode"].replace(
        old_audio, "audio_url=${audio?\"'\"+String(audio).replace(/'/g,'')+\"'\":'NULL'}"
    )
    send = node(wf, "Send for review")["parameters"]
    send["additionalFields"]["caption"] = (
        "={{ $('Final URL').first().json.source==='platform' ? ($('Final URL').first().json.auto ? '🏠 Ролик заказчика по дизайн-проекту (уже на сайте)\\n' : '📣 Реклама moonra из админки\\n') : '' }}"
        "{{ $('Final URL').first().json.title }}\n\n{{ $('Final URL').first().json.caption }}\n{{ $('Final URL').first().json.hashtags }}"
        "{{ $('Final URL').first().json.brief && $('Final URL').first().json.brief.link ? '\\n\\nСсылка: ' + $('Final URL').first().json.brief.link + '\\n(вместо {площадка}: telegram, instagram, youtube, tiktok, vk)' : '' }}"
        "\n\nСтоимость: ${{ Number($json.total_cost_usd).toFixed(2) }}{{ $('Final URL').first().json.cap_ok ? '' : ' · без субтитров' }}"
    )
    return wf


# ---------------------------------------------------------------- P4


def p4() -> dict:
    nodes = [
        {"parameters": {}, "name": "Run", "type": "n8n-nodes-base.executeWorkflowTrigger", "typeVersion": 1, "position": [0, 0]},
        pg(
            "Load",
            "SELECT p.id, p.brief, p.lang, p.content_mode, (SELECT value FROM settings WHERE key='moonra_brand') AS brand,"
            " b.ok, b.reservation_id, b.reason FROM projects p"
            f" CROSS JOIN LATERAL budget_reserve('script:'||p.id::text, p.id, NULL, 'openrouter', '{LLM_MODEL}', 'llm_script', NULL) b"
            " WHERE p.id = $1::uuid AND p.source = 'platform' AND p.status = 'proposed'",
            [220, 0],
            "={{ [ String($json.project_id) ] }}",
        ),
        if_true("Бюджет есть?", "={{ $json.ok }}", [440, 0]),
        pg(
            "Hold",
            "UPDATE projects SET status='budget_hold' WHERE id=$1::uuid RETURNING id",
            [660, 200],
            "={{ [ String($('Load').first().json.id) ] }}",
        ),
        tg("Alert", "=⛔ Стоп-кран: заказ платформы moonra не запущен. Причина: {{ $('Load').first().json.reason }}", [880, 200]),
        code(
            "Prompt",
            "const p=$('Load').first().json; const b=(typeof p.brief==='string'?JSON.parse(p.brief):p.brief)||{};\n"
            "const lang=p.lang||'ru'; const hz=b.orientation==='horizontal'; const ori=hz?'horizontal 16:9':'vertical 9:16'; const vw=hz?'горизонтальных (YouTube, сайт)':'вертикальных (TikTok, Reels, Shorts)';\n"
            "const say=b.voice===false?'закадровый текст 35-50 слов короткими фразами до 6 слов: голоса не будет, текст пойдёт субтитрами поверх кадров':'закадровый текст 40-55 слов (~20 секунд)';\n"
            "const fmt=' Верни ТОЛЬКО JSON {\"title\": до 60 символов, \"caption\": подпись 1-2 предложения, \"hashtags\": 4-6 хештегов через пробел, \"narration\": '+say+' на языке '+lang+', без эмодзи, \"scenes\": ровно 4 объекта {\"image_prompt\": английский промпт фотореалистичного кадра, '+ori+', photorealistic, no text, no people faces, \"motion_prompt\": английский короткий промпт плавного движения камеры}}. Все тексты (title, caption, hashtags, narration) на языке '+lang+'.';\n"
            # Готовый ролик из своих кадров: текст фиксирован, ИИ пишет только заголовок, подпись и хештеги.
            "const own=Array.isArray(b.frames)&&b.frames.length>0&&typeof b.narration==='string'&&b.narration.length>0;\n"
            "let sys, user;\n"
            "if(own){\n"
            " sys='Ты редактор соцсетей бренда moonra. '+'"
            + RULES.replace("'", "\\'")
            + " Верни ТОЛЬКО JSON {\"title\": до 60 символов, \"caption\": подпись 1-2 предложения, \"hashtags\": 4-6 хештегов через пробел} на языке '+lang+'.';\n"
            " user='Закадровый текст ролика: '+b.narration;\n"
            "} else if(b.kind==='design'){\n"
            " sys='Ты сценарист короткого '+(hz?'горизонтального':'вертикального')+' ролика-презентации дизайн-проекта квартиры для заказчика. Спокойный тёплый тон, показываем будущий интерьер: стиль, комнаты, материалы и цвета отделки. Без цен, без имён и адресов. '+'"
            + RULES.replace("'", "\\'")
            + "'+fmt;\n"
            " user='Проект: '+JSON.stringify({style:b.style, rooms:b.rooms})+(b.images&&b.images.length?'. Будет '+b.images.length+' готовых картинок комнат, сцены строго в этом порядке: '+JSON.stringify(b.images.map(i=>i.room_type))+'. Для каждой сцены motion_prompt — плавный проход камеры по этой комнате; image_prompt всё равно напиши.':'');\n"
            "} else {\n"
            " const who={clients:'заказчикам: дизайн, смета, материалы, отчёты, акты и приёмщик; платят строителю напрямую после акта', builders:'строителям: бесплатные смета, отчёты и акты на объектах заказчика', partners:'партнёрам: риэлторам, приёмщикам, магазинам', app:'про приложение и личный кабинет moonra'}[b.audience]||'заказчикам';\n"
            " const cta={clients:'moonra.pro', builders:'moonra.pro/builders', partners:'moonra.pro/partners', app:'moonra.pro'}[b.audience]||'moonra.pro';\n"
            " sys='Ты сценарист рекламных '+vw+' роликов для бренда moonra.\\n\\nО moonra:\\n'+(p.brand||'')+'\\n\\n"
            + RULES.replace("'", "\\'")
            + " Первая фраза — зацепка, последняя — призыв перейти на '+cta+'.'+fmt;\n"
            " user='Ролик '+who+'.'+(b.market?' Рынок: '+b.market+'.':'')+(b.idea?' Идея: '+b.idea:'');\n"
            "}\n"
            f"return [{{json:{{llm_body:{{model:'{LLM_MODEL}',response_format:{{type:'json_object'}},messages:[{{role:'system',content:sys}},{{role:'user',content:user}}]}}}}}}];",
            [660, -100],
        ),
        llm("LLM", [880, -100]),
        code(
            "Script",
            "const p=$('Load').first().json; const b=(typeof p.brief==='string'?JSON.parse(p.brief):p.brief)||{};\n"
            "const raw=$input.first().json.choices[0].message.content; const x=JSON.parse(raw.replace(/^```json\\s*|```$/g,''));\n"
            "const own=Array.isArray(b.frames)&&b.frames.length>0&&typeof b.narration==='string'&&b.narration.length>0;\n"
            "if(!own&&(!x||!x.narration||!Array.isArray(x.scenes)||x.scenes.length<4)) throw new Error('LLM не вернул сценарий для заказа платформы');\n"
            "const imgs=(b.images||[]).map(u=>typeof u==='string'?u:(u&&u.url)).filter(u=>typeof u==='string'&&u.startsWith('https://')).slice(0,4);\n"
            "const scenes=own?b.frames.slice(0,12).map(f=>({image_url:f.url, still:true, dur:f.dur, image_prompt:'', motion_prompt:''}))\n"
            " : x.scenes.slice(0,4).map((s,i)=>imgs.length?{...s, image_url:imgs[i%imgs.length]}:s);\n"
            "const script={narration:own?b.narration:x.narration, scenes, voice:b.voice===false?null:'Rachel', lang:p.lang||'ru', fmt:b.orientation==='horizontal'?'h':'v', brand:(b.brand&&typeof b.brand==='object')?b.brand:null};\n"
            "const pick=(a,c)=>String((own&&a)||c||'');\n"
            "return [{json:{params:[String(p.id), pick(b.title,x&&x.title||'Ролик moonra').slice(0,250), pick(b.caption,x&&x.caption), pick(b.hashtags,x&&x.hashtags), JSON.stringify(script), String(p.reservation_id)]}}];",
            [1100, -100],
        ),
        pg(
            "Commit LLM",
            "SELECT budget_commit($1::bigint) AS committed",
            [1320, -100],
            "={{ [ $json.params[5] ] }}",
        ),
        pg(
            "Save",
            "UPDATE projects SET title=$2, caption=$3, hashtags=$4, script_text=$5, status='ready'"
            " WHERE id=$1::uuid RETURNING id AS project_id, 1 AS attempt",
            [1540, -100],
            "={{ $('Script').first().json.params }}",
        ),
        run_p2("Сделать ролик", [1760, -100], True),
    ]
    conns = {}
    conns.update(link("Run", "Load", "Бюджет есть?"))
    conns["Бюджет есть?"] = {
        "main": [[{"node": "Prompt", "type": "main", "index": 0}], [{"node": "Hold", "type": "main", "index": 0}]]
    }
    conns.update(link("Hold", "Alert"))
    conns.update(link("Prompt", "LLM", "Script", "Commit LLM", "Save", "Сделать ролик"))
    return {
        "id": "p4moonrascript01",
        "name": "P4 moonra: сценарий для заказа платформы",
        "nodes": nodes,
        "connections": conns,
        "active": False,
        "settings": SETTINGS,
    }


# ---------------------------------------------------------------- P5

AUTH = (
    "encode(digest($1,'sha256'),'hex') = (SELECT value FROM settings WHERE key='platform_key_sha256')"
    " AND length($1) >= 32"
)


def respond(name: str, pos: list[int]) -> dict:
    return {
        "parameters": {
            "respondWith": "json",
            "responseBody": "={{ JSON.stringify($json.body) }}",
            "options": {"responseCode": "={{ $json.code }}"},
        },
        "name": name,
        "type": "n8n-nodes-base.respondToWebhook",
        "typeVersion": 1.1,
        "position": pos,
    }


def p5() -> dict:
    token = "const h=$input.first().json.headers||{}; const m=String(h.authorization||h.Authorization||'').match(/^Bearer\\s+(\\S+)$/i); const token=m?m[1]:'';\n"
    nodes = [
        {
            "parameters": {
                "multipleMethods": True,
                "httpMethod": ["POST", "GET"],
                "path": "moonra/jobs",
                "responseMode": "responseNode",
                "options": {},
            },
            "name": "Платформа",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 2,
            "position": [0, 0],
            "webhookId": "6f1d6c52-6d0b-4b8e-9a51-2a4c1f0e7a01",
        },
        # ---- POST: заказ
        code(
            "Заказ: проверка",
            token
            + "const b=$input.first().json.body||{}; const kind=b.kind==='ad'?'ad':(b.kind==='design'||Array.isArray(b.rooms)?'design':'');\n"
            "const t=(v,n)=>v==null?null:String(v).slice(0,n);\n"
            "const langs=['ru','en','kk','uz','vi','id','ms','th','ar']; const lang=langs.includes(b.lang)?b.lang:'ru';\n"
            "let brief=null, title='';\n"
            "if(kind==='design'){\n"
            " const rooms=(Array.isArray(b.rooms)?b.rooms:[]).slice(0,10).map(r=>({room_type:t(r.room_type||r.type,30), area_m2:Number(r.area_m2)||null, finishes:(r.finishes&&typeof r.finishes==='object'&&JSON.stringify(r.finishes).length<4000)?r.finishes:{}}));\n"
            " const images=(Array.isArray(b.images)?b.images:[]).map(u=>typeof u==='string'?{url:u}:(u||{})).filter(u=>typeof u.url==='string'&&u.url.startsWith('https://')&&u.url.length<1000).slice(0,4).map(u=>({url:u.url, room_type:t(u.room_type,30)}));\n"
            " brief={kind, style:t(b.style,30), rooms, images, version:Number(b.version)||null, platform_project:t(b.project_id,40)}; title='Дизайн-проект: '+(t(b.style,30)||'интерьер');\n"
            "} else if(kind==='ad'){\n"
            " const aud=['clients','builders','partners','app'].includes(b.audience)?b.audience:'clients';\n"
            " const fr=(Array.isArray(b.frames)?b.frames:[]).filter(f=>f&&typeof f.url==='string'&&f.url.startsWith('https://')&&f.url.length<1000).slice(0,12).map(f=>({url:f.url, dur:Math.min(10,Math.max(2,Number(f.dur)||5))}));\n"
            " const own=fr.length>0&&typeof b.narration==='string'&&b.narration.trim().length>0;\n"
            " brief={kind, audience:aud, market:t(b.market,40), idea:t(b.idea,1000), ...(own?{frames:fr, narration:t(b.narration,1500), title:t(b.title,100), caption:t(b.caption,500), hashtags:t(b.hashtags,200)}:{})};\n"
            " title=own&&b.title?t(b.title,100):'Реклама moonra: '+aud;\n"
            "}\n"
            # Озвучка, формат и логотип стиля — для обоих видов заказа (без них ролик выходил по умолчанию).
            "if(brief){ brief.voice=b.voice!==false; brief.orientation=b.orientation==='horizontal'?'horizontal':'vertical';\n"
            " const u=v=>typeof v==='string'&&v.startsWith('https://')&&v.length<500?v:null; const br=b.brand;\n"
            " brief.brand=(br&&typeof br==='object'&&u(br.logo))?{key:t(br.key,30), logo:u(br.logo), end_v:u(br.end_v), end_h:u(br.end_h), small:!!br.small}:null; }\n"
            "return [{json:{valid:!!brief, token, params:[token, title, JSON.stringify(brief||{}), lang, kind==='ad'?'ad':'overview']}}];",
            [220, -200],
        ),
        if_true("Заказ верный?", "={{ $json.valid }}", [440, -200]),
        pg(
            "Ключ и заказ",
            f"WITH a AS (SELECT {AUTH} AS ok),"
            " ins AS (INSERT INTO projects (title, status, source, brief, lang, content_mode)"
            "  SELECT $2, 'proposed', 'platform', $3::jsonb, $4, $5 WHERE (SELECT ok FROM a) RETURNING id)"
            " SELECT COALESCE((SELECT ok FROM a), false) AS ok, (SELECT id FROM ins) AS id",
            [660, -200],
            "={{ $json.params }}",
        ),
        code(
            "Заказ: ответ",
            "const r=$input.first().json;\n"
            "if(!r.ok||!r.id) return [{json:{code:401, body:{error:'unauthorized'}, project_id:null}}];\n"
            "return [{json:{code:200, body:{id:String(r.id)}, project_id:String(r.id)}}];",
            [880, -200],
        ),
        respond("Ответить на заказ", [1100, -200]),
        if_true("Принят?", "={{ !!$('Заказ: ответ').first().json.project_id }}", [1320, -200]),
        code("Args", "return [{json:{project_id:$('Заказ: ответ').first().json.project_id}}];", [1540, -200]),
        {
            "parameters": {
                "source": "database",
                "workflowId": {"__rl": True, "value": "p4moonrascript01", "mode": "id"},
                "mode": "once",
                "options": {"waitForSubWorkflow": False},
            },
            "name": "Сценарий и ролик",
            "type": "n8n-nodes-base.executeWorkflow",
            "typeVersion": 1.2,
            "position": [1760, -200],
        },
        code("Неверный заказ", "return [{json:{code:400, body:{error:'bad brief'}}}];", [660, 0]),
        respond("Ответить: ошибка", [880, 0]),
        # ---- GET: статус
        code(
            "Статус: запрос",
            token + "const id=String(($input.first().json.query||{}).id||'').slice(0,40);\n"
            "return [{json:{params:[token, id]}}];",
            [220, 300],
        ),
        pg(
            "Ключ и статус",
            f"WITH a AS (SELECT {AUTH} AS ok)"
            " SELECT COALESCE((SELECT ok FROM a), false) AS ok, $2 AS req, p.status, p.final_video_url, p.title, p.caption, p.hashtags"
            " FROM (SELECT 1) d LEFT JOIN projects p ON (SELECT ok FROM a) AND $2 ~ '^[0-9a-f-]{36}$'"
            " AND p.id::text = $2 AND p.source = 'platform'",
            [440, 300],
            "={{ $json.params }}",
        ),
        code(
            "Статус: ответ",
            "const r=$input.first().json;\n"
            "if(!r.ok) return [{json:{code:401, body:{error:'unauthorized'}}}];\n"
            "if(r.req==='ping') return [{json:{code:200, body:{status:'ok', factory:'moonra'}}}];\n"
            "if(!r.status) return [{json:{code:200, body:{status:'failed', error:'not found'}}}];\n"
            "const done=['approved','published'].includes(r.status)&&r.final_video_url;\n"
            "const failed=['failed','rejected'].includes(r.status);\n"
            "return [{json:{code:200, body:{status:done?'done':(failed?'failed':'processing'), video_url:done?r.final_video_url:null, title:done?r.title:null, caption:done?r.caption:null, hashtags:done?r.hashtags:null}}}];",
            [660, 300],
        ),
        respond("Ответить статус", [880, 300]),
    ]
    conns = {
        "Платформа": {
            "main": [
                [{"node": "Заказ: проверка", "type": "main", "index": 0}],
                [{"node": "Статус: запрос", "type": "main", "index": 0}],
            ]
        },
        "Заказ верный?": {
            "main": [
                [{"node": "Ключ и заказ", "type": "main", "index": 0}],
                [{"node": "Неверный заказ", "type": "main", "index": 0}],
            ]
        },
        "Принят?": {"main": [[{"node": "Args", "type": "main", "index": 0}], []]},
    }
    conns.update(link("Заказ: проверка", "Заказ верный?"))
    conns.update(link("Ключ и заказ", "Заказ: ответ", "Ответить на заказ", "Принят?"))
    conns.update(link("Args", "Сценарий и ролик"))
    conns.update(link("Неверный заказ", "Ответить: ошибка"))
    conns.update(link("Статус: запрос", "Ключ и статус", "Статус: ответ", "Ответить статус"))
    return {
        "id": "p5moonraapi0001",
        "name": "P5 moonra: API для платформы",
        "nodes": nodes,
        "connections": conns,
        "active": False,
        "settings": SETTINGS,
    }


# ---------------------------------------------------------------- P6
# Автопубликация принятых роликов контент-плана в соцсети в их время (слот плана, МСК).
# Ключи соцсетей — в таблице settings (вносит владелец в NocoDB), в репозитории их нет.

IG_API = "https://graph.facebook.com/v23.0"
ERR = {"onError": "continueErrorOutput"}


def code_each(name: str, js: str, pos: list[int]) -> dict:
    n = code(name, js, pos)
    n["parameters"]["mode"] = "runOnceForEachItem"
    return n


def http(name: str, pos: list[int], url: str, method: str = "GET", **extra) -> dict:
    params: dict = {"method": method, "url": url, "options": {"timeout": 300000}}
    form = extra.pop("form", None)
    if form:
        params.update(
            sendBody=True,
            contentType="form-urlencoded",
            bodyParameters={"parameters": [{"name": k, "value": v} for k, v in form]},
        )
    query = extra.pop("query", None)
    if query:
        params.update(sendQuery=True, queryParameters={"parameters": [{"name": k, "value": v} for k, v in query]})
    headers = extra.pop("headers", None)
    if headers:
        params.update(sendHeaders=True, headerParameters={"parameters": [{"name": k, "value": v} for k, v in headers]})
    if extra.pop("file", False):
        params["options"]["response"] = {"response": {"responseFormat": "file", "outputPropertyName": "data"}}
    if extra.pop("full", False):
        params["options"]["response"] = {"response": {"fullResponse": True}}
    params.update(extra)
    return {
        "parameters": params,
        "name": name,
        "type": "n8n-nodes-base.httpRequest",
        "typeVersion": 4.2,
        "position": pos,
        **ERR,
    }


QUEUE_SQL = """WITH cfg AS (
  SELECT COALESCE(setting_num('publish_enabled'),0)=1 AS on_,
         COALESCE(setting_num('publish_auto_approve'),0)=1 AS auto,
         string_to_array(replace(COALESCE((SELECT value FROM settings WHERE key='publish_channels'),''),' ',''),',') AS ch
), due AS (
  SELECT p.id FROM projects p JOIN moonra_plan m ON m.project_id = p.id CROSS JOIN cfg
  WHERE cfg.on_ AND p.final_video_url IS NOT NULL
    AND (p.status = 'approved' OR (cfg.auto AND p.status = 'review'))
    AND ((m.plan_date + m.slot::time) AT TIME ZONE 'Europe/Moscow') <= NOW()
    AND GREATEST((m.plan_date + m.slot::time) AT TIME ZONE 'Europe/Moscow', p.approved_at) > NOW() - INTERVAL '12 hours'
), ins AS (
  INSERT INTO moonra_publications (project_id, channel, status)
  SELECT due.id, c, 'working' FROM due CROSS JOIN cfg CROSS JOIN unnest(cfg.ch) c
  WHERE c IN ('telegram','vk','youtube','instagram')
  ON CONFLICT (project_id, channel) DO NOTHING
  RETURNING id, project_id, channel, external_id, attempts
), upd AS (
  UPDATE moonra_publications u SET status = 'working', updated_at = NOW()
  WHERE u.id IN (
    SELECT x.id FROM moonra_publications x CROSS JOIN cfg
    WHERE cfg.on_ AND x.channel = ANY(cfg.ch) AND x.attempts < 5
      AND (x.status = 'pending'
        OR (x.status = 'processing' AND x.updated_at < NOW() - INTERVAL '4 minutes')
        OR (x.status = 'working' AND x.updated_at < NOW() - INTERVAL '40 minutes'))
    ORDER BY x.id LIMIT 8)
  RETURNING u.id, u.project_id, u.channel, u.external_id, u.attempts
), w AS (SELECT * FROM ins UNION ALL SELECT * FROM upd)
SELECT w.id AS pub_id, w.channel, w.external_id, w.attempts, p.title, p.caption, p.hashtags, p.final_video_url AS video, p.brief,
  (SELECT json_object_agg(key, value) FROM settings WHERE key IN ('tg_channel_id','vk_group_id','vk_token','yt_client_id',
     'yt_client_secret','yt_refresh_token','yt_privacy','ig_user_id','ig_token','moonra_utm_campaign')) AS s
FROM w JOIN projects p ON p.id = w.project_id ORDER BY w.id"""

PREPARE = r"""const j=$input.item.json; const s=(typeof j.s==='string'?JSON.parse(j.s):j.s)||{};
const b=(typeof j.brief==='string'?JSON.parse(j.brief||'null'):j.brief)||{};
const ch=j.channel; const src={telegram:'telegram',vk:'vk',youtube:'youtube',instagram:'instagram'}[ch]||ch;
const link=b.link?'https://'+String(b.link).replace(/^https?:\/\//,'').replace('{площадка}',src):'https://moonra.pro';
const title=String(j.title||'moonra').trim(); const cap=String(j.caption||'').trim(); const tags=String(j.hashtags||'').trim();
const cut=(t,n)=>t.length>n?t.slice(0,n-1)+'…':t;
let text, name=title;
if(ch==='telegram') text=cut([cap,link,tags].filter(Boolean).join('\n\n'),1024);
else if(ch==='vk') text=cut([cap,link,tags].filter(Boolean).join('\n\n'),5000);
else if(ch==='youtube'){ name=cut(title,90)+' #Shorts'; text=cut([cap,link,tags,'#Shorts'].filter(Boolean).join('\n\n'),4900); }
else text=cut([cap,'moonra.pro',tags].filter(Boolean).join('\n\n'),2200);
const ytTags=tags.split(/\s+/).map(t=>t.replace(/^#/,'')).filter(Boolean).slice(0,15);
const phase=ch==='instagram'&&j.external_id?'ig_check':(ch==='instagram'?'ig_new':ch);
return {json:{pub_id:j.pub_id, channel:ch, phase, video:j.video, name, text, ytTags, container:j.external_id||null, s}};"""


def p6() -> dict:
    P = "$('Подготовка').item.json"
    S = P + ".s"
    switch_rules = []
    for key in ["telegram", "vk", "youtube", "ig_new", "ig_check"]:
        switch_rules.append(
            {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [
                        {
                            "id": key,
                            "leftValue": "={{ $json.phase }}",
                            "rightValue": key,
                            "operator": {"type": "string", "operation": "equals"},
                        }
                    ],
                    "combinator": "and",
                },
                "renameOutput": True,
                "outputKey": key,
            }
        )
    tg_send = {
        "parameters": {
            "operation": "sendVideo",
            "chatId": "={{ " + S + ".tg_channel_id }}",
            "file": "={{ " + P + ".video }}",
            "additionalFields": {"caption": "={{ " + P + ".text }}"},
        },
        "name": "TG: отправить",
        "type": "n8n-nodes-base.telegram",
        "typeVersion": 1.2,
        "position": [880, -400],
        "credentials": TG,
        **ERR,
    }
    nodes = [
        {
            "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 10}]}},
            "name": "Каждые 10 минут",
            "type": "n8n-nodes-base.scheduleTrigger",
            "typeVersion": 1.2,
            "position": [0, 0],
        },
        pg("Очередь", QUEUE_SQL, [220, 0]),
        code_each("Подготовка", PREPARE, [440, 0]),
        {
            "parameters": {"rules": {"values": switch_rules}, "options": {}},
            "name": "Соцсеть",
            "type": "n8n-nodes-base.switch",
            "typeVersion": 3.2,
            "position": [660, 0],
        },
        # ---- Telegram (Дзен забирает посты из канала сам через @zen_sync_bot)
        tg_send,
        code_each(
            "TG: итог",
            "const m=$input.item.json.result||$input.item.json; const p=" + P + ";\n"
            "const ch=String(p.s.tg_channel_id||'').replace(/^@/,'');\n"
            "return {json:{pub_id:p.pub_id, external_id:String(m.message_id||''), url:/^[A-Za-z]/.test(ch)&&m.message_id?`https://t.me/${ch}/${m.message_id}`:null}};",
            [1100, -400],
        ),
        # ---- VK: video.save с wallpost=1 сам публикует ролик на стене сообщества
        http(
            "VK: адрес загрузки",
            [880, -200],
            "https://api.vk.com/method/video.save",
            "POST",
            form=[
                ("group_id", "={{ " + S + ".vk_group_id }}"),
                ("name", "={{ " + P + ".name.slice(0,128) }}"),
                ("description", "={{ " + P + ".text }}"),
                ("wallpost", "1"),
                ("access_token", "={{ " + S + ".vk_token }}"),
                ("v", "5.199"),
            ],
        ),
        {
            **code_each(
                "VK: проверка",
                "const r=$input.item.json; if(r.error||!r.response||!r.response.upload_url) throw new Error('VK: '+JSON.stringify(r.error||r).slice(0,300));\n"
                "return {json:r.response};",
                [1100, -200],
            ),
            **ERR,
        },
        http("VK: скачать ролик", [1320, -200], "={{ " + P + ".video }}", file=True),
        http(
            "VK: загрузить",
            [1540, -200],
            "={{ $('VK: проверка').item.json.upload_url }}",
            "POST",
            sendBody=True,
            contentType="multipart-form-data",
            bodyParameters={"parameters": [{"parameterType": "formBinaryData", "name": "video_file", "inputDataFieldName": "data"}]},
        ),
        {
            **code_each(
                "VK: итог",
                "const r=$input.item.json; const v=$('VK: проверка').item.json; if(r.error) throw new Error('VK upload: '+JSON.stringify(r.error).slice(0,300));\n"
                "const owner=r.owner_id||v.owner_id, id=r.video_id||v.video_id;\n"
                "return {json:{pub_id:" + P + ".pub_id, external_id:`${owner}_${id}`, url:`https://vk.com/video${owner}_${id}`}};",
                [1760, -200],
            ),
            **ERR,
        },
        # ---- YouTube Shorts: токен → начало загрузки → файл
        http(
            "YT: токен",
            [880, 0],
            "https://oauth2.googleapis.com/token",
            "POST",
            form=[
                ("client_id", "={{ " + S + ".yt_client_id }}"),
                ("client_secret", "={{ " + S + ".yt_client_secret }}"),
                ("refresh_token", "={{ " + S + ".yt_refresh_token }}"),
                ("grant_type", "refresh_token"),
            ],
        ),
        http(
            "YT: начать загрузку",
            [1100, 0],
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            "POST",
            headers=[
                ("Authorization", "=Bearer {{ $('YT: токен').item.json.access_token }}"),
                ("X-Upload-Content-Type", "video/mp4"),
            ],
            full=True,
            sendBody=True,
            specifyBody="json",
            jsonBody="={{ JSON.stringify({snippet:{title:" + P + ".name, description:" + P + ".text, tags:" + P + ".ytTags,"
            " categoryId:'26', defaultLanguage:'ru', defaultAudioLanguage:'ru' }, status:{privacyStatus:(" + S + ".yt_privacy||'public'),"
            " selfDeclaredMadeForKids:false } }) }}",
        ),
        http("YT: скачать ролик", [1320, 0], "={{ " + P + ".video }}", file=True),
        http(
            "YT: загрузить",
            [1540, 0],
            "={{ $('YT: начать загрузку').item.json.headers.location }}",
            "PUT",
            headers=[
                ("Authorization", "=Bearer {{ $('YT: токен').item.json.access_token }}"),
                ("Content-Type", "video/mp4"),
            ],
            sendBody=True,
            contentType="binaryData",
            inputDataFieldName="data",
        ),
        {
            **code_each(
                "YT: итог",
                "const r=$input.item.json; if(!r.id) throw new Error('YouTube: '+JSON.stringify(r).slice(0,300));\n"
                "return {json:{pub_id:" + P + ".pub_id, external_id:r.id, url:'https://youtube.com/shorts/'+r.id}};",
                [1760, 0],
            ),
            **ERR,
        },
        # ---- Instagram Reels: контейнер → (через 10 минут) статус → публикация
        http(
            "IG: контейнер",
            [880, 200],
            "=" + IG_API + "/{{ " + S + ".ig_user_id }}/media",
            "POST",
            form=[
                ("media_type", "REELS"),
                ("video_url", "={{ " + P + ".video }}"),
                ("caption", "={{ " + P + ".text }}"),
                ("share_to_feed", "true"),
                ("access_token", "={{ " + S + ".ig_token }}"),
            ],
        ),
        {
            **code_each(
                "IG: ждать",
                "const r=$input.item.json; if(!r.id) throw new Error('Instagram: '+JSON.stringify(r).slice(0,300));\n"
                "return {json:{pub_id:" + P + ".pub_id, container:r.id}};",
                [1100, 200],
            ),
            **ERR,
        },
        http(
            "IG: статус",
            [880, 400],
            "=" + IG_API + "/{{ " + P + ".container }}",
            query=[("fields", "status_code"), ("access_token", "={{ " + S + ".ig_token }}")],
        ),
        {
            **code_each(
                "IG: готов?",
                "const st=$input.item.json.status_code; const p=" + P + ";\n"
                "if(st==='ERROR'||st==='EXPIRED') throw new Error('Instagram: обработка ролика '+st);\n"
                "return {json:{pub_id:p.pub_id, container:p.container, ready:st==='FINISHED'}};",
                [1100, 400],
            ),
            **ERR,
        },
        if_true("Готов к публикации?", "={{ $json.ready }}", [1320, 400]),
        http(
            "IG: опубликовать",
            [1540, 400],
            "=" + IG_API + "/{{ " + S + ".ig_user_id }}/media_publish",
            "POST",
            form=[("creation_id", "={{ $json.container }}"), ("access_token", "={{ " + S + ".ig_token }}")],
        ),
        {
            **code_each(
                "IG: итог",
                "const r=$input.item.json; if(!r.id) throw new Error('Instagram publish: '+JSON.stringify(r).slice(0,300));\n"
                "return {json:{pub_id:" + P + ".pub_id, external_id:r.id, url:null}};",
                [1760, 400],
            ),
            **ERR,
        },
        pg(
            "Ждёт обработки",
            "UPDATE moonra_publications SET status='processing', external_id=$2, updated_at=NOW() WHERE id=$1::int RETURNING id",
            [1540, 600],
            "={{ [ $json.pub_id, $json.container ] }}",
        ),
        # ---- Итог и ошибки
        pg(
            "Готово",
            "UPDATE moonra_publications SET status='done', external_id=$2, url=NULLIF($3,''), error=NULL, updated_at=NOW() WHERE id=$1::int RETURNING id",
            [2000, 0],
            "={{ [ $json.pub_id, $json.external_id, $json.url || '' ] }}",
        ),
        code_each(
            "Ошибка",
            "const j=$input.item.json; const e=j.error; const p=" + P + ";\n"
            "let msg=typeof e==='string'?e:(e?(e.message||e.description||e.error_msg||(e.error&&(e.error.message||e.error.error_msg))||JSON.stringify(e)):'без описания');\n"
            "if(e&&e.description&&e.message&&e.description!==e.message) msg=e.message+': '+e.description;\n"
            "msg=String(msg); for(const v of Object.values(p.s||{})){ if(typeof v==='string'&&v.length>=8) msg=msg.split(v).join('***'); }\n"
            "return {json:{pub_id:p.pub_id, error:msg.replace(/access_token=[^&\\s]+/g,'access_token=***').slice(0,500)}};",
            [2000, 300],
        ),
        pg(
            "Записать ошибку",
            "UPDATE moonra_publications SET attempts=attempts+1, status=CASE WHEN attempts+1>=5 THEN 'failed' ELSE 'pending' END,"
            " error=$2, updated_at=NOW() WHERE id=$1::int"
            " RETURNING status, channel, attempts, (SELECT title FROM projects WHERE id=project_id) AS title, error",
            [2220, 300],
            "={{ [ $json.pub_id, $json.error ] }}",
        ),
        if_true("Попытки кончились?", "={{ $json.status === 'failed' }}", [2440, 300]),
        tg(
            "Сообщить об ошибке",
            "=⚠️ Не удалось опубликовать «{{ $json.title }}» в {{ $json.channel }} после {{ $json.attempts }} попыток.\nОшибка: {{ $json.error }}",
            [2660, 300],
        ),
    ]
    conns: dict = {}
    conns.update(link("Каждые 10 минут", "Очередь", "Подготовка", "Соцсеть"))
    conns["Соцсеть"] = {
        "main": [
            [{"node": n, "type": "main", "index": 0}]
            for n in ["TG: отправить", "VK: адрес загрузки", "YT: токен", "IG: контейнер", "IG: статус"]
        ]
    }

    def ok_err(a: str, b: str) -> None:
        conns[a] = {"main": [[{"node": b, "type": "main", "index": 0}], [{"node": "Ошибка", "type": "main", "index": 0}]]}

    chains = [
        ["TG: отправить", "TG: итог", "Готово"],
        ["VK: адрес загрузки", "VK: проверка", "VK: скачать ролик", "VK: загрузить", "VK: итог", "Готово"],
        ["YT: токен", "YT: начать загрузку", "YT: скачать ролик", "YT: загрузить", "YT: итог", "Готово"],
        ["IG: контейнер", "IG: ждать", "Ждёт обработки"],
        ["IG: статус", "IG: готов?", "Готов к публикации?"],
        ["IG: опубликовать", "IG: итог", "Готово"],
    ]
    with_err = {n["name"] for n in nodes if n.get("onError") == "continueErrorOutput"}
    for ch in chains:
        for a, b in zip(ch, ch[1:]):
            if a in with_err:
                ok_err(a, b)
            else:
                conns[a] = {"main": [[{"node": b, "type": "main", "index": 0}]]}
    conns["Готов к публикации?"] = {
        "main": [[{"node": "IG: опубликовать", "type": "main", "index": 0}], [{"node": "Ждёт обработки", "type": "main", "index": 0}]]
    }
    conns.update(link("Ошибка", "Записать ошибку", "Попытки кончились?"))
    conns["Попытки кончились?"] = {"main": [[{"node": "Сообщить об ошибке", "type": "main", "index": 0}], []]}
    return {
        "id": "p6moonrapublish1",
        "name": "P6 moonra: публикация в соцсети",
        "nodes": nodes,
        "connections": conns,
        "active": False,
        "settings": SETTINGS,
    }


def main() -> None:
    base = {w["id"]: w for w in json.loads(BASE.read_text(encoding="utf-8"))}
    out = [p2(base["p2studiovideo001"]), p4(), p5(), p1(base["p1studiodaily001"]), p6()]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: " + ", ".join(w["name"] for w in out))


if __name__ == "__main__":
    main()
