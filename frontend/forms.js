const dialog=$('dialog')
function field(k,t,val,type='number',min=0,max=1e9,step='any'){
 return `<label>${esc(t)}<input type="${type}" name="${k}" value="${esc(val)}" ${type=='number'?`min="${min}" max="${max}" step="${step}"`:'maxlength="96"'} ${type=='date'?'':'required'}></label>`
}
const select=(key,t,rows,v)=>`<label>${t}<select required name="${key}">${options(rows,v)}</select></label>`
let saving=false
async function commit(change,restore=false){
 if(saving)return
 const draft=structuredClone(d)
 try{
   saving=true
   change(draft)
   const result=await api('state?version='+version+(restore?'&restore=true':''),draft,'PUT')
   dialog.close()
   load(result)
   toast('Изменения сохранены')
 }catch(e){
   if(dialog.open)$('#formError').textContent=e.message
   else {render();toast(e.message)}
 }finally{saving=false}
}
function modal(title,content,submit,txt='Сохранить',restore=false){
 dialog.className=''
 dialog.innerHTML=`<form><div class="sectionHead"><h2>${title}</h2>${btn('close','','X','ghost','Закрыть')}</div><div class="fields">${content}</div><div id="formError"></div><footer>${btn('close',submit?'Отмена':'Закрыть')}${submit?`<button class="primary" type="submit">${txt}</button>`:''}</footer></form>`
 $('dialog form').onsubmit=e=>{
   e.preventDefault()
   let values={}
   for(let el of e.target.elements)if(el.name)values[el.name]=el.type=='checkbox'?el.checked:el.type=='number'||['supplier','item'].includes(el.name)?Number(el.value):el.value.trim()
   if(submit)commit(x=>submit(x,values),restore)
 }
 dialog.showModal()
}
function edit(group,id){
 const o=find(group,id)||{}
 if(group=='offers'&&(!d.items.length||!d.suppliers.length))return toast('Добавьте ингредиент и поставщика.')
 const label={items:'Ингредиент',products:'Продукт',offers:'Предложение',suppliers:'Поставщик'}
 let form=group=='offers'?'':field('name','Название',o.name||'','text')
 if(group=='items')form+=field('group','Категория',o.group||'Сырьё','text')+select('unit','Единица учёта',['кг','л','шт'].map(name=>({id:name,name})),o.unit)+field('price','Цена за ед., ₽',o.price??0)+field('stock','На складе, ед.',o.stock??0)+field('expiry','Годен до',o.expiry||'','date')
 if(group=='products')form+=field('price','Цена продажи, ₽',o.price??0)+field('packaging','Упаковка на единицу, ₽',o.packaging??0)
 if(group=='suppliers')form+=field('delivery','Доставка заказа, ₽',o.delivery??0)
 if(group=='offers')form=select('item','Ингредиент',d.items.map(m=>({...m,name:m.name+' ('+m.unit+')'})),o.item||quoteID)+select('supplier','Поставщик',d.suppliers,o.supplier)+field('price','Цена за ед., ₽',o.price??1,'number',.000001,1e8)+field('pack','Фасовка, ед.',o.pack??1,'number',.000001,1e8)+field('minimum','Минимум, ед.',o.minimum??1)+field('limit','Доступно, ед.',o.limit??100)+`<label class="inline"><input name="preferred" type="checkbox" ${o.preferred?'checked':''}>Приоритет в ручном плане</label>`
 modal(label[group],form,(x,v)=>{
   if(o.id)Object.assign(x[group].find(a=>a.id==id),v)
   else{
     const next=Math.max(0,...x[group].map(a=>a.id))+1
     x[group].push({...v,id:next,...(group=='items'?{history:[]}:group=='products'?{recipe:{}}:{})})
     if(group=='products')x.active=next
   }
 })
}
function info(){
 modal('Демонстрационные данные',hint('Учебный пример для овсяного батончика массой 45 г. Все цены, остатки, поставщики и условия закупок вымышлены. Перед расчётом реального заказа замените их своими данными.'))
}
let slideIndex=0
function slides(index){
 const rows=experiment.filter(x=>!x.error)
 const x=rows.find(x=>x.n==10000)||rows.at(-1)
 if(!x)return toast('Сначала настройте рецептуру и предложения.')
 const slides=[
 ['FormulaCost','План закупок и себестоимость пищевого производства',esc(p.name)],
 ['Почему важна сумма заказа','Поставщик с низкой ценой за килограмм может продавать сырьё только крупными партиями. Излишки придётся оплатить сразу.',`Для выпуска ${num(x.n)} шт. закупка по минимальным ценам потребует ${rub(x.plans.cheap.total)} с доставкой.`],
 ['Как программа выбирает поставщиков','Программа вычитает пригодные складские остатки из потребности с учётом производственных потерь. Для каждого предложения она подбирает целое число упаковок.', 'Решатель SCIP минимизирует расходы на сырьё и доставку в пределах бюджета. Он учитывает минимальную партию и доступный объём.'],
 ['Три способа закупки',table(['Выпуск, шт.','Вручную','По цене','FormulaCost'],rows.map(y=>[num(y.n),rub(y.plans.manual.total),rub(y.plans.cheap.total),rub(y.plan.total)])),'Для каждой партии расчёт начинается с одинаковых запасов. Бюджет не ограничен. Показаны выполнимые планы.'],
 [`Закупка для ${num(x.n)} шт.`,`<strong>${rub(x.saving)}</strong> экономии по сравнению с ручным выбором поставщиков.`,`Сумма заказа снижается с ${rub(x.plans.manual.total)} до ${rub(x.plan.total)}. Доставка стоит ${rub(x.plan.delivery)}. Излишек после закупки составляет ${remains(x.plan)}.`],
 ['Экономика партии',`При продаже всей партии выручка составит ${rub(x.revenue)}. Расходы с учётом налога и комиссии составят ${rub(x.total)}.`,`Чистая прибыль по модели составляет ${rub(x.profit)}. В затраты входит только израсходованная часть сырья.`],
 ['Проверка перед закупкой','В демоверсии часть цен и складские остатки условные. Для рабочего плана нужны актуальные предложения поставщиков и данные инвентаризации.', 'Пересчёт сценария покажет, как изменение цены сырья скажется на прибыли. План закупок можно выгрузить в Excel.']
 ]
 slideIndex=(index+slides.length)%slides.length
 const [title,body,note]=slides[slideIndex]
 dialog.className='slides'
 dialog.innerHTML=`<div class="sectionHead"><b>FormulaCost ${d.demo?' / Демо-данные':''}</b>${btn('close','','X','ghost','Закрыть')}</div><article><h1>${title}</h1><div>${body}</div><p>${note}</p></article><footer>${slideIndex+1} / ${slides.length} ${btn('prev','Назад')}${btn('next','Далее','ArrowRight','primary')}</footer>`
 if(!dialog.open)dialog.showModal()
}
document.addEventListener('keydown',e=>{
 if(dialog.open&&dialog.className=='slides'&&['ArrowRight','ArrowLeft'].includes(e.key))slides(slideIndex+(e.key=='ArrowLeft'?-1:1))
})
document.addEventListener('click',e=>{
 const action=e.target.closest('[data-action]')?.dataset.action
 if(!action)return
 const [a,k,id]=action.split(':')
 if(Object.hasOwn(nav,a)){location.hash=a;return}
 switch(a){
 case 'menu':document.body.classList.toggle('opened');break
 case 'download':downloadReport(k,id);break
 case 'theme':localStorage.theme=localStorage.theme=='dark'?'light':'dark';render();break
 case 'close':dialog.close();break
 case 'info':info();break
 case 'slides':slides(0);break
 case 'next':slides(slideIndex+1);break
 case 'prev':slides(slideIndex-1);break
 case 'choose':commit(x=>x.active=+k);break
 case 'range':range=+k;render();break
 case 'quotes':quoteID=+k;location.hash='suppliers';break
 case 'edit':edit(k,id);break
 case 'del':modal('Удалить запись?',hint(esc(find(k,id).name||'Предложение поставщика')),(x)=>{
   x[k]=x[k].filter(row=>row.id!=id)
   if(k=='products'&&x.active==id)x.active=x.products[0]?.id||1
 },'Удалить');break
 case 'expenses':modal('Финансы за период',Object.entries(expenses).map(([key,t])=>field(key,t,d.expenses[key],'number',0,key=='loss'?99:t.includes('%')?100:1e9)).join(''),(x,v)=>x.expenses=v);break
 case 'batch':modal('Параметры партии',field('volume','Объём выпуска, шт.',d.volume,'number',1,1e7,1)+field('budget','Бюджет закупки, ₽',d.budget)+hint('Укажите 0, чтобы снять ограничение бюджета.'),(x,v)=>Object.assign(x,v),'Рассчитать');break
 case 'recipe':
   if(!d.items.length){toast('Сначала добавьте ингредиенты.');break}
   modal('Состав на одну единицу',d.items.map(m=>field(m.id,m.name+', '+unit(m),p.recipe[m.id]||0)).join('')+hint('Нулевой расход удаляет компонент из состава.'),(x,v)=>x.products.find(a=>a.id==p.id).recipe=Object.fromEntries(Object.entries(v).filter(([,q])=>q>0)));break
 case 'preset':
   if(k=='reset')$('#scenario').reset()
   else if(k=='price')$('#scenario [name=change]').value=20
   else $('#scenario [name=volume]').value=2*d.volume
   simulate();break
 case 'demo':commit(x=>x.demo=!d.demo);break
 case 'backup':{
   const a=document.createElement('a');a.download='FormulaCost-'+today+'.json'
   a.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);break}
 case 'restore':$('#backup').click();break
 }
})
document.addEventListener('change',async e=>{
 const {id,value,files}=e.target
 if(id=='product')commit(x=>x.active=+value)
 if(id=='ingredient'){priceID=+value;render()}
 if(id=='quotes'){quoteID=+value;render()}
 if(id=='backup'&&files[0])try{
   const backup=JSON.parse(await files[0].text())
   if(!Array.isArray(backup?.items))throw Error()
   modal('Заменить текущие данные?',hint('Выбран файл '+esc(files[0].name)+'. Текущие справочники будут заменены.'),x=>{for(let k of Object.keys(x))x[k]=backup[k]},'Восстановить',true)
 }catch{toast('Не удалось прочитать файл FormulaCost.')}finally{e.target.value=''}
})
let timer
document.addEventListener('input',e=>{
 if(e.target.closest('#scenario')){
   ++serial
   $('#simulation').innerHTML=hint('Пересчитываем сценарий…')
   clearTimeout(timer);timer=setTimeout(simulate,200)
 }
})
document.addEventListener('submit',e=>e.preventDefault())
document.addEventListener('pointermove',e=>{
 const t=e.target.closest('[data-tip]'),el=$('#tip')
 el.hidden=!t
 if(t){el.textContent=t.dataset.tip;el.style.left=Math.min(e.clientX+12,innerWidth-el.offsetWidth-12)+'px';el.style.top=Math.max(8,e.clientY-45)+'px'}
})
window.addEventListener('hashchange',()=>{if(d){render();window.scrollTo(0,0)}})
window.addEventListener('resize',draw)
async function heartbeat(){
 try{
   const ping=await api('ping')
   if(ping.build){$('#offline')?.remove();return}
 }catch{}
 if(!$('#offline')){
   const banner=document.createElement('div')
   banner.id='offline';banner.className='warn'
   banner.textContent='Эта вкладка потеряла связь с актуальной версией. Откройте FormulaCost через ярлык.'
   $('#shell').prepend(banner)
 }
}
setInterval(heartbeat,30000)
heartbeat()
api('state').then(load).catch(e=>{$('main').textContent='Ошибка загрузки. '+e.message;console.error(e)})
