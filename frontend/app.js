'use strict'
const $=s=>document.querySelector(s)
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const num=(n,k=2)=>n==null?'—':Number(n).toLocaleString('ru-RU',{maximumFractionDigits:k}).replace(/^(\d)(\d{3})(?=,|$)/,'$1 $2')
const rub=(n,k=2)=>n==null?'—':((k===2&&!Number.isInteger(+n))?Number(n).toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2}).replace(/^(\d)(\d{3}),/,'$1 $2,'):num(n,k))+' ₽'
const qty=(x,u)=>num(x,6)+' '+u
const pct=n=>n==null?'—':num(n,1)+' %'
const date=(v,short=false)=>new Date(v+'T12:00').toLocaleDateString('ru-RU',{day:'numeric',month:short?'short':'long',year:short?undefined:'numeric'}).replace(' г.','')
const icon=(key,size=19)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[key].map(([tag,props])=>`<${tag} ${Object.entries(props).map(([k,v])=>k+'="'+v+'"').join(' ')}/>`).join('')}</svg>`
const btn=(a,t,i='',cls='',title='')=>`<button type="button" class="${cls}" data-action="${a}" title="${esc(title||t)}" aria-label="${esc(title||t)}">${i?icon(i,18):''}${t}</button>`
const link=(page,t)=>`<a href="#${page}">${t} ${icon('ArrowRight',16)}</a>`
const nav={
 home:['Главная','LayoutDashboard'],products:['Продукция','Package'],items:['Ингредиенты','Leaf'],
 recipes:['Рецептуры','BookOpen'],stock:['Склад','Warehouse'],suppliers:['Поставщики','Truck'],
 optimize:['Оптимизация','SlidersHorizontal'],finance:['Финансы','Wallet'],scenarios:['Сценарии','ChartSpline'],
 reports:['Отчёты','FileText'],settings:['Настройки','Settings'],help:['Инструкция','CircleHelp']
}
let d,r,p,version,today,page,priceID,range=90,scenario,experiment,notice
const find=(group,id)=>d[group].find(x=>x.id==id)
const options=(rows,value)=>rows.map(x=>`<option value="${x.id}" ${x.id==value?'selected':''}>${esc(x.name)}</option>`).join('')
const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('')||`<tr><td colspan="${heads.length}" class="empty">Пока нет записей</td></tr>`}</tbody></table></div>`
const panel=(title,body,act='',sub='')=>`<section><div class="sectionHead"><div><h2>${title}</h2>${sub?`<small>${sub}</small>`:''}</div>${act}</div>${body}</section>`
const hint=t=>`<p class="hint">${t}</p>`
const warn=t=>`<div class="warn">${icon('CircleAlert')}${esc(t)}</div>`
const actions=(g,id)=>`<div class="row">${btn('edit:'+g+':'+id,'','Pencil','ghost','Изменить')}${btn('del:'+g+':'+id,'','Trash2','ghost danger','Удалить')}</div>`
const unit=m=>({кг:'г',л:'мл',шт:'шт'})[m.unit]
const cost=(m,q)=>q*m.price/(m.unit=='шт'?1:1000)
const colors=['#079b73','#487cf6','#f5b444','#875edd','#3ac4cd','#ff826f']
const strategy={manual:'Ручной выбор',cheap:'Минимальная цена',optimal:'FormulaCost'}
const expenses={salary:'Зарплаты',rent:'Аренда',energy:'Электроэнергия, ₽/шт.',logistics:'Логистика сбыта',tax:'Налог с выручки, %',marketing:'Маркетинг',commission:'Комиссия, %',loss:'Потери сырья, %',other:'Прочие расходы'}
function toast(t){
 $('#toast').textContent=t;$('#toast').className='show'
 clearTimeout(notice);notice=setTimeout(()=>$('#toast').className='',4000)
}
async function api(url,body,method='POST'){
 const res=await fetch('/api/'+url,body?{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 if(!res.ok){
   const msg=(await res.json().catch(()=>({}))).detail
   throw Error(typeof msg=='string'?msg:'Проверьте значения полей и диапазоны чисел.')
 }
 return res.json()
}
function load(response){
 ;({data:d,result:r,version,today}=response)
 p=find('products',d.active);experiment=null;scenario=null
 if(!find('items',quoteID))quoteID=0
 render()
}
function render(){
 page=Object.hasOwn(nav,location.hash.slice(1))?location.hash.slice(1):'home'
 document.title=nav[page][0]+' · FormulaCost'
 document.body.classList.remove('opened')
 $('#tip').hidden=true
 const dark=localStorage.theme=='dark'
 document.documentElement.classList.toggle('dark',dark)
 const entry=k=>`<a href="#${k}" class="${page==k?'active':''}">${icon(nav[k][1],20)}${nav[k][0]}</a>`
 $('aside').innerHTML=`<a href="#home" class="brand"><img src="/app.ico" width="36" height="36">Formula<span>Cost</span></a>
 <nav>${entry('home')}<label>Производство</label>${Object.keys(nav).slice(1,6).map(entry).join('')}<label>Аналитика</label>${Object.keys(nav).slice(6,10).map(entry).join('')}</nav>
 <nav class="bottom">${entry('settings')}${entry('help')}</nav>`
 $('header').innerHTML=`<div class="row">${btn('menu','','Menu','ghost mobile','Меню')}<span class="crumb">${icon('Factory',18)} Производство ${icon('ChevronRight',15)}</span><b>${nav[page][0]}</b></div>
 <div class="row">${d.demo?btn('info','Демо-данные','Database','demo'):''}${btn('theme','',dark?'Sun':'Moon','ghost','Сменить тему')}<span class="avatar">FC</span></div>`
 const title=page=='home'?'Обзор производства':page=='optimize'?'Оптимизация закупок':nav[page][0]
 $('main').innerHTML=`<div class="title"><h1>${title}</h1><div class="row filters"><label class="picker">${icon('Package',17)}<select id="product" aria-label="Продукт">${options(d.products,p.id)}</select>${icon('ChevronDown',15)}</label>${btn('batch',num(d.volume)+' шт.','SlidersHorizontal','batch')}${page=='home'?btn('optimize','Оптимизировать','ArrowLeftRight','primary'):''}</div></div><div id="content"></div>`
 $('#content').innerHTML=({home,products,items,recipes,stock,suppliers,optimize,finance,scenarios,reports,settings,help})[page]()
 if(page=='scenarios') simulate()
 if(page=='reports') runExperiment()
 draw()
}
function kpi(i,t,v,sub,style=''){
 return `<section class="kpi ${style}"><div><span class="badge">${icon(i,20)}</span>${t}</div><strong>${v}</strong><small>${sub}</small></section>`
}
function metrics(x){
 return `<div class="grid four">${kpi('Package','Себестоимость',rub(x.unit),'за единицу продукции')}
 ${kpi('Wallet','Выручка',rub(x.revenue),'Цена продажи '+rub(x.revenue/x.n),'blue')}
 ${kpi('TrendingUp','Чистая прибыль',rub(x.profit),'Рентабельность '+pct(x.roi),'violet')}
 ${kpi('Coins','Экономия',rub(x.saving),pct(x.plans.manual.total?100*x.saving/x.plans.manual.total:0)+' от ручной закупки','green')}</div>`
}
function home(){
 return (r.error?warn(r.error)+hint(link(r.needs.length?'optimize':'recipes','Перейти к настройке')):metrics(r))+
 `<div class="grid charts">${prices()}${r.error?'':donut()}</div>`+(r.error?needs():planTable(true))
}
function prices(){
 const m=find('items',priceID)||d.items[0]
 if(!m)return panel('Динамика цен',hint('Добавьте первый ингредиент.'))
 const a=m.history.filter(([dt])=>new Date(today)-new Date(dt)<=range*86400000)
 const diff=m.price-a[0]?.[1]
 return panel('Динамика цен',`<div class="chartHead"><strong>${rub(m.price)}<small> / ${m.unit}</small></strong>
 ${a[0]?.[1]?`<span class="pill ${diff>0?'orange':''}">${icon(diff>0?'ArrowUpRight':'ArrowDownRight',15)}${pct(Math.abs(100*diff/a[0][1]))}</span>`:''}
 <div class="switch">${[30,90,365].map((x,i)=>btn('range:'+x,['1 мес','3 мес','Год'][i],'',range==x?'chosen':'')).join('')}</div></div>
 <div id="plot"></div>`,`<select aria-label="Ингредиент на графике" id="ingredient">${options(d.items,m.id)}</select>`)
}
function draw(){
 const el=$('#plot')
 if(!el)return
 const m=find('items',priceID)||d.items[0]
 const data=m.history.filter(([dt])=>new Date(today)-new Date(dt)<=range*86400000)
 if(!data.length){el.innerHTML=hint('Нет изменений за период.');return}
 const w=el.clientWidth,h=el.clientHeight-32,v=data.map(t=>t[1]),n=v.length
 const low=Math.min(...v),high=Math.max(...v),delta=Math.max(.01,(high-low)/4)
 const base=10**Math.floor(Math.log10(delta))
 const step=[1,1.5,2,2.5,3,4,5,6,8,10,12.5].map(k=>base*k).find(s=>Math.floor(low/s)*s+4*s>=high)
 const min=Math.max(0,(Math.floor(low/step)-(low===high?2:0))*step)
 const x=i=>48+(w-74)*(n==1?.5:i/(n-1)),y=i=>h-(v[i]-min)/(4*step)*(h-12)
 let grid='',path='M'+x(0)+' '+y(0),labels='',points=''
 for(let i=0;i<5;i++){
   let yy=h-i*(h-12)/4
   grid+=`<text x="0" y="${yy+4}">${num(min+step*i,2)}</text><path d="M46 ${yy} H${w-10}" stroke="var(--line)" stroke-dasharray="4 4"/>`
 }
 data.forEach((t,i)=>{
   if(i){let mid=(x(i)+x(i-1))/2;path+=` C${mid} ${y(i-1)} ${mid} ${y(i)} ${x(i)} ${y(i)}`}
   if(i%Math.ceil(n/Math.max(2,Math.floor(w/80)))==0)labels+=`<text x="${x(i)}" y="${h+24}" text-anchor="middle">${date(t[0],true)}</text>`
   points+=`<circle cx="${x(i)}" cy="${y(i)}" r="${i==n-1?5:3.4}" fill="var(--card)" stroke="var(--green)" stroke-width="2.4"/><circle cx="${x(i)}" cy="${y(i)}" r="13" fill="transparent" data-tip="${date(t[0])} · ${rub(t[1])}"/>`
 })
 el.innerHTML=`<svg width="100%" height="100%"><defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#10b981" stop-opacity=".23"/><stop offset="1" stop-color="#10b981" stop-opacity=".015"/></linearGradient></defs>${grid}${labels}<path d="${path} L${x(n-1)} ${h} H${x(0)}Z" fill="url(#fade)"/><path d="${path}" stroke="var(--green)" stroke-width="3" fill="none"/>${points}</svg>`
}
function donut(){
 const c=Object.values(r.costs),a=[c[0],c[1],c[3],c[4]+c[5],c[2]], names=['Сырьё','Упаковка','Постоянные¹','Налог и комиссия','Энергия']
 let start=0,legend='',rings=''
 a.forEach((v,i)=>{
   const share=r.total?v/r.total*100:0
   const tip=names[i]+' · '+rub(v)
   rings+=`<circle data-tip="${tip}" cx="90" cy="90" r="73" pathLength="100" stroke="${colors[i]}" stroke-dasharray="${Math.max(0,share-.42)} 100" stroke-dashoffset="${-start}"/>`
   start+=share
   legend+=`<div data-tip="${tip}"><i style="background:${colors[i]}"></i>${names[i]}<b>${pct(share)}</b></div>`
 })
 return panel('Структура затрат',`<div class="ringBox"><div class="ring"><svg viewBox="0 0 180 180" fill="none" stroke-width="24">${rings}</svg><div><small>На единицу</small><strong>${rub(r.unit)}</strong></div></div><div class="legend">${legend}</div></div><small class="note">¹ С учётом доставки сырья</small>`,btn('finance','','ArrowUpRight','ghost','Финансы'))
}
function planTable(short=false){
 return panel('План закупок',(r.plan.lines.length?table(['Ингредиент','Поставщик','Фасовки','Количество','Цена за ед.','Сумма'],r.plan.lines.map(l=>[esc(l.item),esc(l.supplier),num(l.packs)+' × '+qty(l.pack,l.unit),qty(l.qty,l.unit),rub(l.price),'<b>'+rub(l.amount)+'</b>'])):hint('Запасов на складе достаточно. Закупка не требуется.'))+
 `<div class="foot"><span>Доставка ${rub(r.plan.delivery)}</span><b>Итого ${rub(r.plan.total)}</b></div>`,short?link('optimize','К оптимизации'):link('reports','Скачать план'),rub(r.plan.total)+' с доставкой')
}
