"""Offline, read-only Arabic catalog. All candidate text is escaped."""
from html import escape as e
from catalog import GROUPS

CHANGES={"baseline":"خط أساس","modified":"تغيّرت الملفات","added":"جديدة","unchanged":"دون تغيير",
         "review-changed":"تغيّر الفحص"}
TITLES={
"frontend-design":"تصميم واجهات الويب","design-critique":"مراجعة التصميم","ux-copy":"كتابة نصوص الواجهة",
"accessibility-review":"تدقيق سهولة الوصول","test-driven-development":"التطوير بالاختبارات",
"systematic-debugging":"تشخيص أخطاء البرمجيات","verification-before-completion":"التحقق قبل التسليم",
"writing-plans":"كتابة خطط التنفيذ","storyboard-creation":"تخطيط مشاهد الفيديو",
"explainer-video-guide":"إعداد فيديو توضيحي","remotion-captions":"توقيت الترجمة",
"pdf":"معالجة ملفات PDF","doc-coauthoring":"الكتابة التعاونية للمستندات","internal-comms":"المراسلات الداخلية",
"sql-queries":"استعلامات SQL","statistical-analysis":"التحليل الإحصائي","validate-data":"تدقيق البيانات",
"ai-automation-workflows":"أتمتة المهام","webapp-testing":"اختبار تطبيقات الويب","ticket-triage":"فرز طلبات الدعم"}
REASONS={"allowed-tools":"تقييد الأدوات يحتاج إلى تطبيق فعلي",
         "user-invocable":"المصدر يقيّد الاستدعاء المباشر"}


def render(data):
    rows=data["rows"]
    blocked=sum(r["status"]=="blocked" for r in rows)
    collisions=sum(bool(r["conflicts"]) for r in rows)
    cards=[]
    for r in sorted(rows,key=lambda item:(item["status"]=="blocked",item["name"])):
        title=TITLES.get(r["name"],r["name"])
        state=r["status"]
        tags=" · ".join(r["tags"]) or "عام"
        query=" ".join([r["name"],title,r["source"],r["description"],tags]+[GROUPS[t] for t in r["tags"]])
        badge="متوقفة" if state=="blocked" else "للمراجعة"
        notes=[REASONS.get(k,k) for k in r["controls"]]+r["conflicts"]
        if not notes and state=="blocked":
            notes=r["issues"]
        if r.get("controls_changed"):
            notes.append("تغيّرت إعدادات التحكم")
        warning='<p class="warning">'+e(" · ".join(notes))+'</p>' if notes else ""
        changed=" · ".join(r.get("changed_files",[]))
        cards.append(f'''<details data-q="{e(query.casefold())}" data-s="{state}" data-c="{int(bool(r['conflicts']))}" data-u="{r['change']}" data-n="{r['score']}">
<summary><div><strong>{e(title)}</strong><br><bdi>{e(r["name"])}</bdi></div><span>{e(tags)}</span>
<div class="grade">{r["score"]}<small> / 100</small></div><span class="{state}">{badge}</span></summary>
<section>{warning}<p dir="auto">{e(r["description"])}</p><p>المصدر　<bdi>{e(r["id"])}</bdi></p>
<p>{CHANGES[r["change"]]}　·　عدد الملفات {len(r["files"])}</p><bdi>{e(changed)}</bdi></section></details>''')
    removed=" · ".join(e(s) for s in data["removed"])
    counts=[("المهارات",len(rows)),("للمراجعة",len(rows)-blocked),("متوقفة",blocked),("فيها تعارض",collisions)]
    stats="".join(f"<div><b>{v}</b>{k}</div>" for k,v in counts)
    choices="".join('<option>'+t+'</option>' for t in GROUPS)
    return '''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';script-src 'unsafe-inline';style-src 'unsafe-inline'">
<title>USC · دليل المهارات</title><style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f6;color:#152e41;font:16px/1.6 Arial,sans-serif}main{width:min(1070px,94%);margin:26px auto}header{background:#102e40;color:#fff;border-radius:20px;padding:25px 30px}h1,p{margin:5px 0}header bdi{color:#77ebcf;letter-spacing:2px;font-weight:bold}header p{color:#e1edf2}nav,form{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:17px}nav div{border-inline-start:2px solid #4dc8b4;padding-inline-start:16px}nav b{display:block;font-size:28px}form{grid-template-columns:2fr 1fr 1fr 1fr auto;margin-bottom:14px}input,select,button{min-width:0;font:inherit;padding:10px;background:white;border:1px solid #b0c1cb;border-radius:10px;color:inherit}button{background:#135b59;color:white;cursor:pointer}details{background:white;border:1px solid #dae4ea;border-radius:12px;margin:8px 0;overflow-wrap:anywhere}summary{display:grid;grid-template-columns:2fr 1.2fr .7fr .85fr 20px;align-items:center;gap:10px;cursor:pointer;padding:16px 20px}summary:after{content:'+';font-size:22px;color:#14645e}details[open] summary:after{content:'−'}details[open]{border-color:#3c8e88}summary bdi,small,footer,output{color:#516a79;font-size:14px}section{padding:14px 20px;border-top:1px solid #d3dee3}summary span{font-size:15px}.grade{font-weight:bold;direction:ltr;text-align:center}.review,.blocked{justify-self:start;padding:3px 10px;border-radius:20px;background:#d8f5eb;color:#115848}.blocked,.warning{background:#fff0da;color:#7e4104}.warning{padding:8px;border-radius:7px}footer{margin:20px 0}*:focus-visible{outline:3px solid #1678b8}summary:hover{background:#f5fbfb}
@media(max-width:720px){nav,form{grid-template-columns:1fr 1fr}input{grid-column:1/-1}summary{grid-template-columns:minmax(0,1fr) auto 18px;padding:12px}summary div:first-child{grid-column:1/3}summary:after{grid-row:1;grid-column:3}.grade{text-align:right}summary span:first-of-type{grid-row:3;grid-column:1/3}header{padding:17px}h1{font-size:25px}}
</style><main><header><bdi>USC / 2.2</bdi><h1>دليل المهارات</h1><p>اختر مهارة لعرض مصدرها وقيودها. الدرجة تقيّم توافق الملفات فقط.</p><nav>'''+stats+'''</nav></header>
<form><input type="search" aria-label="بحث" placeholder="ابحث بالعربي أو بالإنجليزية"><select aria-label="المجال"><option value="">كل المجالات</option>'''+choices+'''</select>
<select aria-label="الحالة"><option value="">كل الحالات</option><option value="review">للمراجعة</option><option value="blocked">متوقفة</option><option value="conflict">تعارض</option><option value="updated">جديدة أو معدّلة</option></select>
<select aria-label="الترتيب"><option value="default">الترتيب الأصلي</option><option value="grade">الأعلى توافقاً</option></select><button type="reset">إعادة الضبط</button></form><output aria-live="polite"></output>
<article>'''+''.join(cards)+'''</article><footer>نتائج الفحص عند إنشاء الدليل. التصفية محلية ولا تغيّر التثبيت. التعارضات تشمل الأسماء المكررة والإصدارات المثبّتة بأرقام دقيقة فقط.</footer>'''+('<p>غابت عن العيّنة الجديدة　'+removed+'</p>' if removed else '')+'''
<script>
const f=document.querySelector('form'),list=document.querySelector('article'),all=[...list.children];
const [q,group,statusBy,sortBy]=f.elements;
function show(){
let visible=0;
const words=q.value.trim().toLowerCase().split(/\\s+/),s=statusBy.value;
const items=all.slice();
if(sortBy.value==='grade')items.sort((a,b)=>b.dataset.n-a.dataset.n);
for(const el of items){
const d=el.dataset;
el.hidden=!(words.every(t=>d.q.includes(t))&&el.querySelector('summary span').textContent.includes(group.value)&&
(!s||s===d.s||(s==='conflict'&&d.c==='1')||(s==='updated'&&['modified','added','review-changed'].includes(d.u))));
if(!el.hidden)visible++;list.append(el)}
document.querySelector('output').textContent=visible?'عرض '+visible+' من '+all.length:'ماكو نتائج مطابقة';
}
f.oninput=show;f.onsubmit=ev=>ev.preventDefault();f.onreset=()=>setTimeout(()=>{all.forEach(x=>x.open=false);show()},0);show();
</script></main></html>'''
