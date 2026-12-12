import {score} from "./score.mjs"
const original=window.fetch.bind(window)
const model=original(new URL("./trees.json",import.meta.url)).then(r=>r.json())
const key="cart-rescue.v2"
let rows=[]
try {rows=JSON.parse(sessionStorage.getItem(key)||"[]")} catch {}
const active=new Map()
function save(){
 rows=rows.slice(0,100)
 try{sessionStorage.setItem(key,JSON.stringify(rows))}catch{}
}
const respond=data=>Response.json(data)
window.fetch=async (url,init={})=>{
 if(!String(url).startsWith('/api/'))return original(url,init)
 const path=url.split('?')[0].slice(5)
 const b=JSON.parse(init.body||'{}')
 const id=b.session_id
 if(path==='v1/event'){
   const f=active.get(id)||{session_id:id,payment_failures:0,time_on_page:0,idle_time:0,viewed_shipping:false,cart_value:0}
   if(b.type==='payment_attempt'&&b.success===false)f.payment_failures++
   if(b.type==='page_view')f.time_on_page+=b.duration||0
   if(b.type==='idle')f.idle_time+=b.duration||0
   if(b.type==='view_shipping')f.viewed_shipping=true
   if(b.cart_value!=null)f.cart_value=b.cart_value
   active.set(id,{...f,last_event_ts:Date.now()/1000})
   return respond({features:f})
 }
 if(path==='score-session'||path==='v1/evaluate-session'){
   const f={...active.get(id),...b}
   const start=performance.now()
   const risk=score(await model,f)
   const trigger=risk>.65
   const diagnosis=!trigger?null:f.payment_failures?'PAYMENT_FAILURE':f.viewed_shipping?'HIGH_SHIPPING':'PRICE_SHOPPING'
   const action=!trigger||f.is_holdout_control?'DO_NOTHING':f.payment_failures?'UPI_RETRY_DRAWER':f.viewed_shipping?'EXPRESS_DELIVERY_WAIVER':'TARGETED_DISCOUNT'
   const prev=rows.find(r=>r.session_id===id)
   const result={session_id:id,action,diagnosis,risk_score:risk,rescue_triggered:trigger,model_version:'XGBoost 2.0',decision_latency_ms:performance.now()-start,
    confidence_score:Math.max(0,1-Math.abs(risk-.5)*1.5),confidence_lower:Math.max(0,risk-.1),confidence_upper:Math.min(1,risk+.1),
    incremental_margin_impact:0,expected_discount_cost:0,expected_recovery_value:0,self_check_passed:true,self_check_notes:[],channel_used:'in_app',cost_per_decision_usd:0}
   rows=[{...result,diagnosis:diagnosis||'LOW_RISK',selected_action:action,timestamp:new Date().toISOString(),cart_value:f.cart_value||0,
      is_holdout_control:!!f.is_holdout_control,converted:prev?.converted||false,margin_impact:prev?.margin_impact||0,
      incremental_margin:0,discount_cost:0,recovery_value:0,consent_compliant:true,top_features:{},session_timeline:[
        {step:'Scored in browser',time:'',type:'ai',detail:Math.round(risk*100)+'% risk'},
        {step:action,time:'',type:'ai'}]},...rows.filter(r=>r.session_id!==id)]
   save()
   return respond(result)
 }
 if(path==='conversions'){
   const row=rows.find(r=>r.session_id===id)
   if(!row)return Response.json({detail:'Unknown session'},{status:404})
   row.converted=b.converted
   row.margin_impact=b.margin_impact||0
   save()
   return respond(b)
 }
 if(path==='v1/audit-log')return respond({sessions:rows})
 if(path==='v1/active-sessions')return respond({sessions:Array.from(active.values())})
 if(path.startsWith('v1/session/'))return respond(rows.find(r=>r.session_id===decodeURIComponent(path.split('/')[2]))||{})
 const recovered=rows.filter(r=>r.converted&&r.action!=='DO_NOTHING')
 const total=rows.length
 const sum=(a,k)=>a.reduce((s,r)=>s+r[k],0)
 const group=k=>Array.from(new Set(rows.map(r=>r[k])),name=>rows.filter(r=>r[k]===name))
 const by=k=>Object.fromEntries(group(k).map(g=>[g[0][k],g.length]))
 const metrics={total_sessions:total,recovered_carts:recovered.length,recovered_revenue:sum(recovered,'cart_value'),
  saved_margin:sum(recovered,'margin_impact'),average_latency:sum(rows,'decision_latency_ms')/(total||1)}
 if(path==='analytics')return respond(metrics)
 if(path==='dashboard')return respond({...metrics,converted_sessions:rows.filter(r=>r.converted).length,conversion_rate:rows.filter(r=>r.converted).length/(total||1),
  action_breakdown:by('action'),diagnosis_breakdown:by('diagnosis'),avg_risk_score:sum(rows,'risk_score')/(total||1),avg_decision_latency_ms:metrics.average_latency})
 if(path==='v1/business-insights')return respond({insights:[],diagnosis_breakdown:group('diagnosis').map(g=>({diagnosis:g[0].diagnosis,total:g.length,converted:g.filter(r=>r.converted).length,avg_risk:sum(g,'risk_score')/g.length})),
  action_effectiveness:group('action').map(g=>({action:g[0].action,total:g.length,recovered:g.filter(r=>r.converted).length,avg_discount:0})),
  recent_7d:{sessions:total,recovered:recovered.length,revenue:metrics.recovered_revenue}})
 return Response.json({detail:'Unavailable in browser'},{status:404})
}
