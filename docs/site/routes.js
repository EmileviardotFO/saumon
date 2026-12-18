function renderRoutes(d){
  const {book:b,health,cells,windows}=d.routes, root=$('page')
  const options=(items,chosen)=>Object.entries(items).map(([key,v])=>'<option value="'+esc(key)+'" '+(key===chosen?'selected':'')+'>'+esc(Array.isArray(v)?v.join(' · HS '):v)+'</option>').join('')
  const pick=(id,title,list,chosen)=>'<label>'+title+'<select id="'+id+'">'+options(list,chosen)+'</select></label>'
  const peers=Object.fromEntries(Object.entries(b.origins).filter(([k])=>k!=='FO'))
  root.innerHTML='<div class="route-panel"><div class="card ctrl">'+pick('rtp','Product',b.products,'2')+pick('rtd','Destination',b.markets,'US')+pick('rto','Compare Faroes with',peers,'NO')+'</div><div class="route-panel" id="rtbody"></div></div>'
  const n=(v,k=2)=>Number.isFinite(v)?v.toLocaleString('en-US',{minimumFractionDigits:k,maximumFractionDigits:k}):'—'
  const signed=v=>Number.isFinite(v)?(v>0?'+':'')+n(v):'—'
  const rate=v=>!Number.isFinite(v)?'—':v>0&&v<.01?'&lt;0.01%':+v.toFixed(2)+'%'
  const cost=v=>v>0&&v<.01?'&lt;0.01':n(v)
  const link=(title,url)=>/^https:\/\//.test(url)?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(title)+'</a>':''
  const table=(cols,rows)=>'<div class="tblw"><table><thead><tr>'+cols.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>'
  const row=(xs,on)=>'<tr class="'+(on?'chosen':'')+'">'+xs.map(x=>'<td>'+x+'</td>').join('')+'</tr>'
  const jump=(id,k,label)=>'<button type="button" class="jump" data-target="'+id+'" data-code="'+esc(k)+'">'+esc(label)+'</button>'
  const diff=(a,c)=>Number.isFinite(a?.rate)&&Number.isFinite(c?.rate)?c.rate-a.rate:null
  const delta=x=>x==null?'—':'<span class="'+(x>0?'good':x<0?'bad':'')+'">'+signed(x)+'</span>'
  let base=10, extra=''
  function draw(){
    const f=$('rtp').value,m=$('rtd').value,o=$('rto').value,us=m==='US',g=cells[m][f],a=g.FO,c=g[o],who=esc(b.origins[o]),dest=esc(b.markets[m])
    const pp=diff(a,c),h=health[m],confirmed=us&&a.arrival!=null&&c?.arrival!=null
    const net=confirmed?c.arrival-a.arrival:null
    const key=us?(confirmed?(Math.abs(net)<.005?'Similar arrival values':'$'+n(Math.abs(net))+'/kg '+(net>0?'lower':'higher')):'No paired observation'):pp==null?'Rate missing':pp===0?'Same reference rate':n(Math.abs(pp))+' pp '+(pp>0?'lower duty':'higher duty')
    const text=us?(confirmed?'Faroes $'+n(a.arrival)+' vs '+who+' $'+n(c.arrival)+' per kg at first entry. Faroese saving on charges and calculated duty alone: '+signed(c.freight+c.duty-a.freight-a.duty)+' USD/kg.':'Both origins need reported shipments and cost data for this product.'):('Faroes '+rate(a.rate)+' vs '+who+' '+rate(c?.rate)+'. '+esc(b.notes[m]||'Confirm HS classification, preferential origin and applicable duties.'))
    let out='<div class="pair"><section class="key"><div class="eye2">'+dest+' · '+esc(b.products[f][0])+' · FO vs '+esc(o)+'</div><h2>'+key+'</h2><p>'+text+'</p></section>'
    out+='<section class="card"><h3>Market access</h3><p class="sub">'+(h?esc(h[1])+' '+link(h[0],h[2]):'Check the importing authority.')+'</p>'
    if(m==='EU')out+='<p class="sub">'+link('Faroese veterinary protocol',b.euFO)+' · '+(f==='5'?link('Review Listeria controls for ready-to-eat products',b.rte):link('If eaten raw, verify freezing or documented exemption',b.raw))+'</p>'
    out+='<p class="sub">'+(f==='5'?'Check ready-to-eat status, process and shelf life.':f==='1'||f==='3'?'Verify frozen chain, packaging and product-specific certificate.':'Verify chilled transit time and remaining shelf life.')+' Check the exact plant and origin. No clearance assumed.</p></section></div>'
    const columns=us?['Origin','Tonnes','Duty %','Customs','Duty','Charges','Arrival']:['Origin','Tonnes','Reference duty','FO edge · pp']
    out+='<section class="card"><h3>'+dest+' · '+esc(b.products[f][0])+'</h3><p class="sub">'+esc(windows[us?1:0])+' · '+(us?'US Census · USD/kg of product':'National exports · product weight · tariff reference '+esc(b.edition))+'</p>'
    out+=table(columns,Object.entries(g).map(([k,r])=>row([k==='FO'?'Faroes':jump('rto',k,b.origins[k]),n(r.t,1),rate(r.rate),...(us?[n(r.customs),cost(r.duty),cost(r.freight),n(r.arrival)]:[k==='FO'?'·':delta(diff(a,r))])],k==='FO'||k===o)))
    out+='<p class="sub">'+(us?'Arrival = customs value + calculated duty + freight, insurance and related import charges. Different mixes and sizes affect unit values. Calculated duty may differ from duty paid.':'No comparable freight series for this route. A dash means unavailable. No shipment does not imply no market access.')+'</p></section>'
    if(!us&&pp!=null){
      out+='<section class="card"><h3>How much extra freight can the duty gap absorb?</h3><p class="sub">Illustration at equal customs value. Enter a hypothetical freight difference outside the duty base, positive if the Faroes cost more. Excludes tax and other costs.</p><div class="pair line"><label>Common customs value · €/kg<input type="number" step=".01" min="0" id="rtbase" value="'+base+'"></label><label>Faroes minus '+who+' · €/kg<input type="number" step=".01" id="rtgap" placeholder="No quote" value="'+extra+'"></label></div><p id="rtanswer" class="line" aria-live="polite"></p></section>'
    }
    out+='<section class="card"><h3>United States · Faroes vs '+who+'</h3><p class="sub">USD/kg · '+esc(windows[1])+'. A positive saving favours the Faroes. Select a product to see the underlying flows.</p>'
    out+=table(['Product','FO tonnes','Duty saving','Charges saving','Arrival saving'],Object.entries(cells.US).map(([k,v])=>{
      const fo=v.FO,peer=v[o],ok=fo?.arrival!=null&&peer?.arrival!=null
      return row([jump('rtp',k,b.products[k][0]),n(fo.t,1),delta(ok?peer.duty-fo.duty:null),delta(ok?peer.freight-fo.freight:null),delta(ok?peer.arrival-fo.arrival:null)],k===f)
    }))+'</section>'
    out+='<section class="card"><h3>Tariff matrix · '+esc(b.products[f][0])+'</h3><p class="sub">Select a market to inspect it. Positive differences favour the Faroes vs '+who+'. US calculated duties are shown separately for each product.</p>'
    const keys=Object.keys(b.origins)
    out+=table(['Destination',...keys,'FO edge · pp','FO tonnes'],Object.entries(cells).filter(([k])=>k!=='US').map(([k,v])=>row([jump('rtd',k,b.markets[k]),...keys.map(j=>rate(v[f][j]?.rate)),delta(diff(v[f].FO,v[f][o])),n(v[f].FO.t,1)],m===k)))
    out+='<p class="sub">Indicative rates · '+esc(b.edition)+' · before quota relief. Whole fish reductions in China may be temporary. Recheck EU and UK quotas and Thai staging. US costs are accessible in the destination selector.</p></section>'
    out+='<section class="card"><h3>Sources and limits</h3><p class="sub">'+esc(d.method)+' Access review '+esc(b.checked)+'.</p><div class="refs line">'+[link('Norwegian Seafood Council',b.source),link('US Census',b.census),link('Hong Kong Customs',b.freePorts[0]),link('Singapore Customs',b.freePorts[1])].join('')+'</div></section>'
    $('rtbody').innerHTML=out
    if(!us&&pp!=null){
      function calculate(){
        base=$('rtbase').value;extra=$('rtgap').value
        const edge=Number(base)*pp/100
        $('rtanswer').textContent=base===''||Number(base)<=0?'Enter a positive value.':(edge<0?'Freight saving required: €'+n(-edge)+'/kg.':'Additional freight budget: €'+n(edge)+'/kg.')+(extra===''?' No transport estimate.':' Net Faroese saving: '+signed(edge-Number(extra))+' €/kg.')
      }
      $('rtbase').oninput=$('rtgap').oninput=calculate;calculate()
    }
  }
  for(const id of ['rtp','rtd','rto'])$(id).onchange=()=>{extra='';draw()}
  $('rtbody').onclick=ev=>{const btn=ev.target.closest('button.jump');if(btn){const el=$(btn.dataset.target);el.value=btn.dataset.code;if(el.id==='rtp')$('rtd').value='US';el.onchange();root.scrollIntoView({block:'start'})}}
  $('stamp').textContent=d.meta.data_to
  draw()
}
