// The server has already enforced budgets, masks, cooldowns and incompatibility.
// Project the exact language of permitted bundles onto the next click, in any order.
export function planMenu(legal,picks){
  const next=new Set()
  let exact=null
  for(const row of legal){
    const rest=row.slice()
    if(!picks.every(x=>{
      const i=rest.indexOf(x)
      if(i<0)return false
      rest.splice(i,1)
      return true
    }))continue
    if(!rest.length)exact=row
    for(const x of rest)next.add(x)
  }
  return {next,exact}
}
