"""Standalone, script-free Arabic benchmark report."""
from html import escape


def render(report):
    def fmt(value):
        return "غير متاح" if value is None else escape(str(value))
    def field(code):
        kind,_,number=code.partition(":")
        return {"include":"غياب العنصر "+number,"exclude":"ظهور العنصر المحظور "+number,
                "execution":"خطأ في التشغيل","max_chars":"تجاوز طول النص",
                "max_lines":"تجاوز عدد الأسطر","exact":"اختلاف النص"}[kind]
    def tag(name):
        return '<bdi dir="ltr">'+escape(name)+'</bdi>'
    leaders="، ".join(map(tag,report["leaders"]))
    headline=("تعادل بين " if len(report["leaders"])>1 else "الأعلى في هذه المقارنة ") + leaders if leaders else "لا توجد توصية"
    reason={"quality":"حسب عدد المحاولات التي استوفت كل الشروط",
            "tokens":"حُسم التعادل بأقل استهلاك للتوكنات","latency_ms":"حُسم التعادل بأقل زمن وسيط",
            "cost_usd":"حُسم التعادل بأقل كلفة","missing_metric":"بيانات المفاضلة غير مكتملة",
            "missing_cost":"لا تكفي بيانات الكلفة للتحقق من الميزانية","over_budget":"تجاوز الجميع الميزانية",
            "no_pass":"لم تنجح أي محاولة مؤهلة","all_blocked":"جميع المهارات مستبعدة"}[report["reason"]]
    blocks=[]
    for row in report["rows"]:
        rate=row["pass_pct"]
        status="مستبعدة" if rate is None else f'{rate:g}%'
        items=[]
        for trial in row["results"]:
            detail="، ".join(("غياب "+escape(trial["labels"][code]) if code in trial["labels"] else field(code) for code in trial["failures"])) or "اجتازت جميع الشروط"
            items.append(f'<li><span>{fmt(trial["case"])} · محاولة {trial["trial"]}</span><strong>{detail}</strong></li>')
        stats=[("التوافق المبدئي",str(row["compatibility"])+"/100"),
               ("وسيط الزمن (مللي ثانية)",row["latency_ms"]),("مجموع التوكنات",row["tokens"]),
               ("الكلفة بالدولار",row["cost_usd"])]
        data="".join(f'<div><dt>{label}</dt><dd>{fmt(n)}</dd></div>' for label,n in stats)
        blocks.append(f'''<article><header><h2>{tag(row["name"])}</h2><b dir="ltr">{status}</b></header>
        <progress max="100" value="{rate or 0}" aria-label="نسبة الاجتياز"></progress>
        <p>{row["passed"]} من {row["total"]} محاولة ناجحة</p><dl>{data}</dl>
        <details><summary>تفاصيل المحاولات</summary><ul>{"".join(items) or "لم تُشغّل بسبب عائق في المراجعة"}</ul></details></article>''')
    return f'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>USC · مقارنة المهارات</title><style>
*{{box-sizing:border-box}}body{{background:#f3f6f6;color:#132d36;font:16px/1.65 Arial,sans-serif;margin:0}}
main{{width:min(900px,93%);margin:30px auto;overflow-wrap:anywhere}}section,article{{padding:22px 26px;border-radius:16px;margin:14px 0}}
section{{background:#103444;color:white}}small,b{{color:#007262;font-weight:bold}}small{{color:#80ebcf;letter-spacing:1px}}
article{{background:white;border:1px solid #d9e4e4;break-inside:avoid}}header,li{{display:flex;justify-content:space-between;align-items:center;gap:12px}}
h1,h2,p,dd{{margin:0}}p,dt{{color:#51676e;font-size:15px}}section p{{color:#d4e8ec}}h1{{font-size:26px;margin:8px 0}}b{{font-size:22px}}
dl{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}dd{{font-weight:bold}}progress{{width:100%;height:13px;accent-color:#008372}}
summary{{cursor:pointer;color:#006456;font-weight:bold}}summary:focus-visible{{outline:3px solid #2271af}}ul{{padding:0}}li{{border-top:1px solid #d3e3e2;padding:7px 0}}
@media(max-width:620px){{dl{{grid-template-columns:1fr 1fr}}section,article{{padding:16px}}h1,h2{{font-size:20px}}li{{display:block}}strong{{display:block}}}}
</style><main><header><bdi>USC / 2.0</bdi><span>مقارنة أداء المهارات</span></header>
<section><small>{len(blocks)} مهارات · {report["cases"]} حالات · عدد التكرارات لكل حالة {report["repeats"]}</small>
<h1>{headline}</h1><p>{reason}</p><p>{fmt(report["environment"])}</p></section>
{"".join(blocks)}
<p>نسبة الاجتياز تحسب المحاولات التي استوفت جميع شروط النص. التوافق المبدئي فحص مستقل للملفات. الزمن والتوكنات والكلفة تعتمد على سجلات التشغيل، ولا تُقدّر عند غيابها.</p>
<p>لا يعرض هذا التقرير نصوص الطلبات أو الإجابات. ترقيم العناصر بحسب ترتيب الشروط في ملف الاختبار.</p></main></html>'''
