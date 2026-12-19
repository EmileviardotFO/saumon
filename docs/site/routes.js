function renderRoutes(d){
  const {book:b,health,cells,status}=d.routes, root=$('page')
  const options=(items,chosen)=>Object.entries(items).map(([key,v])=>'<option value="'+esc(key)+'" '+(key===chosen?'selected':'')+'>'+esc(Array.isArray(v)?v.join(' · HS '):v)+'</option>').join('')
  const pick=(id,title,list,chosen)=>'<label>'+title+'<select id="'+id+'">'+options(list,chosen)+'</select></label>'
  const peers=Object.fromEntries(Object.entries(b.origins).filter(([k])=>k!=='FO'))
  root.innerHTML='<div class="route-panel"><div class="card ctrl">'+pick('rtp','Product',b.products,'2')+pick('rtd','Destination',b.markets,'US')+pick('rto','Compare Faroes with',peers,'NO')+'</div><div class="route-panel" id="rtbody"></div></div>'
  const n=(v,k=2)=>Number.isFinite(v)?v.toLocaleString('en-US',{minimumFractionDigits:k,maximumFractionDigits:k}):''
  const signed=v=>Number.isFinite(v)?(v>0?'+':'')+n(v):''
  const rate=v=>!Number.isFinite(v)?'':v>0&&v<.01?'&lt;0.01%':+v.toFixed(2)+'%'
  const cost=v=>v>0&&v<.01?'&lt;0.01':n(v)
  const link=(title,url)=>/^https?:\/\//.test(url)?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(title)+'</a>':''
  const table=(cols,rows)=>'<div class="tblw"><table><thead><tr>'+cols.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>'
  const row=(xs,on)=>'<tr class="'+(on?'chosen':'')+'">'+xs.map(x=>'<td>'+x+'</td>').join('')+'</tr>'
  const jump=(id,k,label)=>'<button type="button" class="jump" data-target="'+id+'" data-code="'+esc(k)+'">'+esc(label)+'</button>'
  const diff=(a,c)=>Number.isFinite(a?.rate)&&Number.isFinite(c?.rate)?c.rate-a.rate:null
  const delta=x=>x==null?'':'<span class="'+(x>0?'good':x<0?'bad':'')+'">'+signed(x)+'</span>'
  function draw(){
    const f=$('rtp').value,m=$('rtd').value,o=$('rto').value,us=m==='US',g=cells[m][f],a=g.FO,c=g[o]
    const who=esc(b.origins[o]),dest=esc(b.markets[m]),info=status[m][f],h=health[m]
    const paired=us&&a.arrival!=null&&c?.arrival!=null,net=paired?c.arrival-a.arrival:null
    const key=paired?(Math.abs(net)<.005?'Similar arrival values':'$'+n(Math.abs(net))+'/kg '+(net>0?'lower':'higher')):a.t!=null?n(a.t,3)+' t from the Faroes':'No verified Faroese import'
    const src=info.source?esc(info.source)+' · '+esc(info.month)+' · '+esc(info.code):'No verified import observation in '+esc(d.routes.period)
    const text=paired?'Faroes $'+n(a.arrival)+' vs '+who+' $'+n(c.arrival)+' per kg at first entry. Different product mixes can affect this comparison.':'Only import declarations are compared. Export reports are shown separately.'
    let out='<div class="pair"><section class="key"><div class="eye2">'+dest+' · '+esc(b.products[f][0])+' · '+esc(o)+' vs FO</div><h2>'+key+'</h2><p>'+src+'</p><p>'+text+'</p></section>'
    out+='<section class="card"><h3>Market access</h3><p class="sub">'+(h?esc(h[1])+' '+link(h[0],h[2]):'')+'</p>'
    if(m==='EU')out+='<p class="sub">'+link('Faroese veterinary protocol',b.euFO)+' · '+(f==='5'?link('Ready-to-eat controls',b.rte):link('Raw consumption and parasite controls',b.raw))+'</p>'
    out+='<p class="sub">Authority references reviewed '+esc(b.checked)+'. Verify the exact product, plant and origin. No clearance assumed.</p></section></div>'
    const columns=us?['Origin','Import t','Duty %*','Customs','Duty','Charges','Arrival']:['Origin','Import t','Duty %','Freight/kg']
    out+='<section class="card"><h3>'+dest+' · '+esc(b.products[f][0])+'</h3><p class="sub">'+src+(us?' · USD/kg of product':'')+'</p>'
    out+=table(columns,Object.entries(g).map(([k,r])=>row([k==='FO'?'Faroes':jump('rto',k,b.origins[k]),n(r.t,3),rate(r.rate),...(us?[n(r.customs),cost(r.duty),cost(r.freight),n(r.arrival)]:[''])],k==='FO'||k===o)))
    out+='<p class="sub">'+(us?'* Calculated duty / customs value. Arrival includes import charges such as freight and insurance. Neither a statutory rate nor a freight quote.':'Only confirmed duty treatment is shown. Taxes and other charges are separate.')+' Empty cells are unknown.'+(info.url?' '+link('Source',info.url):'')+'</p></section>'
    if(us){
      out+='<section class="card"><h3>US · Faroes vs '+who+'</h3><p class="sub">USD/kg · positive differences favour the Faroes.</p>'
      out+=table(['Product','Month','FO t','Duty saving','Charges saving','Arrival saving'],Object.entries(cells.US).map(([k,v])=>{
        const fo=v.FO,peer=v[o],ok=fo?.arrival!=null&&peer?.arrival!=null
        return row([jump('rtp',k,b.products[k][0]),esc(status.US[k].month),n(fo.t,3),delta(ok?peer.duty-fo.duty:null),delta(ok?peer.freight-fo.freight:null),delta(ok?peer.arrival-fo.arrival:null)],k===f)
      }))+'</section>'
    }
    const keys=Object.keys(b.origins)
    out+='<section class="card"><h3>Reported imports · '+esc(b.products[f][0])+'</h3><p class="sub">Tonnes by origin. Select a destination to review the source and conditions.</p>'
    out+=table(['Destination','Month','Source',...keys],Object.entries(cells).map(([k,v])=>row([jump('rtd',k,b.markets[k]),esc(status[k][f].month),esc(status[k][f].source),...keys.map(j=>n(v[f][j]?.t,3))],m===k)))+'</section>'
    out+='<section class="card"><h3>Producer exports to '+dest+'</h3><p class="sub">Separate evidence by dispatch country. Dates may differ. No conversion to imports.</p>'
    out+=table(['Exporter','Month','Export t'],Object.entries(g).map(([k,r])=>row([esc(b.origins[k]),esc(r.export_month||''),n(r.export_t,3)],k==='FO'||k===o)))+'</section>'
    out+='<section class="card"><h3>Sources and limits</h3><p class="sub">'+esc(d.method)+' Duty exemptions checked '+esc(d.routes.freePortCheck)+'.</p><div class="refs line">'+[link('US Census',b.census),link('Hong Kong Customs',b.freePorts[0]),link('Singapore Customs',b.freePorts[1])].join('')+'</div></section>'
    $('rtbody').innerHTML=out
  }
  for(const id of ['rtp','rtd','rto'])$(id).onchange=draw
  $('rtbody').onclick=ev=>{const btn=ev.target.closest('button.jump');if(btn){$(btn.dataset.target).value=btn.dataset.code;draw();root.scrollIntoView({block:'start'})}}
  $('stamp').textContent='Eligible months · '+d.routes.period
  draw()
}
