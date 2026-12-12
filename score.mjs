// Browser inference for the bundled binary logistic XGBoost model.
export function score(model, b) {
  const t=b.time_on_page||0, i=b.idle_time||0, p=b.payment_failures||0, v=b.cart_value||0;
  const shipping=Number(!!b.viewed_shipping), idle=Math.min(i/Math.max(t,1e-6),1);
  const x=[t,i,p,v,shipping,idle,Math.min(100000,v*60/Math.max(t-i,1e-6)),
    p/Math.max(t/60,1e-6),shipping*Math.min(idle*2,1),(1-idle)*.6+Math.min(t/300,1)*.4,
    shipping*.3+(p===0)*.2+(idle<.3)*.2+(t>120)*.15+(v>0)*.15,
    v?Math.max(0,(v-(b.cost_basis||0))/v):0].map(Math.fround)
  let z=Math.fround(Math.log(model.base/(1-model.base)))
  for(const [left,right,index,value] of model.trees){
    let n=0
    while(left[n]!==-1)n=x[index[n]]<Math.fround(value[n])?left[n]:right[n]
    z=Math.fround(z+Math.fround(value[n]))
  }
  const raw=1/(1+Math.exp(-z))
  const a=model.x,c=model.y
  const k=a.findIndex(q=>q>=raw)
  if(k<0)return c[c.length-1]
  if(!k)return c[0]
  return c[k-1]+(c[k]-c[k-1])*(raw-a[k-1])/(a[k]-a[k-1])
}
