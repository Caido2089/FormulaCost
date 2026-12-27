function products(){
 return panel('Каталог продукции',table(['Название','Цена продажи','Упаковка','Компоненты','',''],d.products.map(x=>[
 esc(x.name),rub(x.price),rub(x.packaging),Object.keys(x.recipe).length,x.id==p.id?'<span class="pill">Выбрано</span>':btn('choose:'+x.id,'Выбрать'),actions('products',x.id)])),
 btn('edit:products','Новый продукт','Plus','primary'))+hint('Выберите продукт, затем откройте '+link('recipes','его рецептуру'))
}
function items(){
 return panel('Справочник сырья',table(['Ингредиент','Категория','Учётная цена','Остаток','Предложения',''],d.items.map(m=>[
 esc(m.name),esc(m.group),rub(m.price)+' / '+m.unit,qty(m.stock,m.unit),btn('quotes:'+m.id,String(d.offers.filter(o=>o.item==m.id).length)+' шт.','Truck','ghost'),actions('items',m.id)])),
 btn('edit:items','Новый ингредиент','Plus','primary'))+`<div class="grid charts">${prices()}${panel('История изменений',table(['Дата','Учётная цена'],[...((find('items',priceID)||d.items[0])?.history||[])].reverse().map(([dt,v])=>[date(dt),rub(v)])))}</div>`
}
function recipes(){
 let sum=0,weight=0
 const rows=d.items.filter(m=>p.recipe[m.id]).map(m=>{
   let q=p.recipe[m.id],v=cost(m,q);sum+=v;if(m.unit=='кг')weight+=q
   return [esc(m.name),qty(q,unit(m)),rub(m.price)+' / '+m.unit,rub(v,5)]
 })
 return panel(esc(p.name),table(['Ингредиент','На единицу','Учётная цена','Стоимость'],rows)+
 `<div class="foot"><span>Масса сырья ${qty(weight,'г')}</span><b>Сырьё на единицу ${rub(sum,5)}</b></div>`,
 btn('recipe','Изменить состав','Pencil','primary'),'Без потерь, упаковки и доставки')+hint('В финансовом расчёте используются цены закупки для недостающего сырья и учётная стоимость складских запасов.')+needs()
}
function needs(){
 return panel('Потребность в сырье',table(['Ингредиент','С учётом потерь','Пригодный остаток','Не хватает'],r.needs.map(m=>[
 esc(m.name),qty(m.need,m.unit),m.expired?'Срок истёк':qty(m.stock,m.unit),m.gap?qty(m.gap,m.unit):'<span class="pill">В наличии</span>'])),link('stock','На склад'))
}
function stock(){
 return panel('Остатки на складе',table(['Ингредиент','В наличии','Годен до','Статус',''],d.items.map(m=>{
 let days=(new Date(m.expiry)-new Date(today))/86400000
 return [esc(m.name),qty(m.stock,m.unit),m.expiry?date(m.expiry):'—',`<span class="pill ${days<=30?'orange':''}">${days<0?'Срок истёк':days<=30?'До 30 дней':m.expiry?'В норме':'Срок не задан'}</span>`,btn('edit:items:'+m.id,'Изменить','Pencil','ghost')]
 })),link('items','Ингредиенты'))+hint('Просроченное сырьё исключается из расчёта. Планирование не меняет фактический остаток.')+needs()
}
let quoteID=0
function suppliers(){
 return panel('Предложения',table(['Ингредиент','Поставщик','Цена','Фасовка','Мин. партия','Доступно','Приоритет',''],d.offers.filter(o=>!quoteID||o.item==quoteID).map(o=>{
 const m=find('items',o.item)
 return [esc(m.name),esc(find('suppliers',o.supplier).name),rub(o.price)+' / '+m.unit,qty(o.pack,m.unit),qty(o.minimum,m.unit),qty(o.limit,m.unit),o.preferred?'<span class="pill">Ручной</span>':'—',actions('offers',o.id)]
 })),btn('edit:offers','Предложение','Plus','primary'),`<select id="quotes" aria-label="Фильтр по сырью"><option value="0">Все ингредиенты</option>${options(d.items,quoteID)}</select>`)+
 hint('В ручном плане сначала используются отмеченные предложения. Доставка оплачивается один раз на поставщика.')+
 panel('Поставщики',table(['Название','Доставка за заказ',''],d.suppliers.map(s=>[esc(s.name),rub(s.delivery),actions('suppliers',s.id)])),btn('edit:suppliers','Поставщик','Plus'))
}
function optimize(){
 let intro=panel('Параметры партии',`<div class="foot">${num(d.volume)} шт. · Бюджет ${d.budget?rub(d.budget):'без ограничений'} ${link('suppliers','Проверить предложения')}</div>`,btn('batch','Изменить','SlidersHorizontal','primary'))
 if(r.error)return intro+warn(r.error)+needs()
 return intro+panel('Сравнение способов закупки',table(['Способ','Сырьё','Доставка','Итого','Лишнее сырьё'],Object.entries(strategy).map(([k,t])=>{
   const a=r.plans[k]
   return [k=='optimal'?'<b class="good">'+t+'</b>':t,rub(a.total-a.delivery),rub(a.delivery),rub(a.total)+(a.over?' (выше бюджета)':''),remains(a)]
 })),`<span class="pill">Экономия ${rub(r.saving)}</span>`)+planTable()+needs()
}
const remains=a=>Object.entries(a.remains).map(([u,v])=>qty(v,u)).join(', ')||'—'
function finance(){
 return (r.error?warn(r.error):metrics(r)+`<div class="grid halves">${panel('Затраты за период',table(['Статья','Сумма'],Object.entries(r.costs).map(([k,v])=>[k,rub(v)]))+`<div class="foot"><b>Итого</b><b>${rub(r.total)}</b></div>`)}${donut()}</div>`+
 panel('Точка безубыточности',hint(r.breakEven===null?'Не удалось подтвердить безубыточный объём при текущих ограничениях.':`При продаже <b>${num(r.breakEven)} шт.</b> прибыль составит ${rub(r.breakEvenProfit)}. Закупка и доставка пересчитаны для этого объёма.`),link('scenarios','Проверить сценарии')))+
 panel('Расходы и потери',table(['Статья','Значение'],Object.entries(expenses).map(([k,t])=>[t,num(d.expenses[k])])),btn('expenses','Изменить','Pencil','primary'),'Суммы в рублях на один плановый период, если не указано иное')
}
function scenarios(){
 return panel('Параметры сценария',`<form id="scenario" class="fields">
 ${field('volume','Объём, шт.',d.volume,'number',1,10000000,1)}
 ${field('sale','Цена продажи, ₽',p.price)}
 ${field('change','Изменение цен поставщиков, %',0,'number',-99,1000)}
 ${field('target','Цель по прибыли, ₽',100000)}
 <label>Способ закупки<select name="strategy">${['optimal','manual','cheap'].map(k=>`<option value="${k}">${strategy[k]}</option>`).join('')}</select></label>
 <div class="row">${btn('preset:price','Сырьё +20 %')}${btn('preset:volume','Объём ×2')}${btn('preset:reset','Сбросить')}</div></form>`,'','Изменения не сохраняются в базовом плане.')+'<div id="simulation"></div>'
}
let serial=0
async function simulate(){
 const f=$('#scenario'),id=++serial
 if(!f||!f.checkValidity()){if(f)$('#simulation').innerHTML=warn('Проверьте параметры сценария.');return}
 let data=Object.fromEntries(new FormData(f))
 try{
 const x=await api('scenario?version='+version,data)
 if(id!==serial||!$('#simulation'))return
 if(x.error){$('#simulation').innerHTML=warn(x.error);return}
 const a=[['Выручка',r.revenue,x.revenue],['Все затраты',r.total,x.total],['Прибыль',r.profit,x.profit],['Закупка',r.plan?.total,x.plan.total]]
 const max=Math.max(1,...a.flatMap(row=>row.slice(1).map(v=>Math.abs(v||0))))
 const bars=a.map(([t,v1,v2])=>`<div class="bars"><b>${t}</b><div>${[v1,v2].map((v,i)=>`<div><div class="track"><div data-tip="${t} · ${rub(v)}" style="width:${100*Math.abs(v||0)/max}%;background:${v<0?'#ef6262':colors[1-i]}"></div></div><b>${rub(v)}</b></div>`).join('')}</div></div>`).join('')
 $('#simulation').innerHTML=panel('Сравнение планов',bars,'','Сверху — базовый план, снизу — сценарий. Убыток показан красным.')+
 panel('Целевая прибыль',hint(x.target===null?'Для указанной цели не найден подходящий объём. Проверьте цену, доступность сырья и бюджет.':`Цель ${rub(data.target)} достигается при продаже <b>${num(x.target)} шт.</b> Расчётная прибыль — ${rub(x.targetProfit)}.`)+
 hint(x.breakEven===null?'Безубыточный объём не подтверждён.':`Безубыточный объём — ${num(x.breakEven)} шт. Прибыль — ${rub(x.breakEvenProfit)}.`)+
 hint('Для указанных объёмов закупки пересчитаны отдельно. Из-за смены поставщиков возможны и меньшие подходящие объёмы.'))
 }catch(e){if(id===serial&&$('#simulation'))$('#simulation').innerHTML=warn(e.message)}
}
const reportNames={recipe:'Калькуляционная карта',plan:'План закупок',finance:'Финансовый отчёт',experiment:'Сравнение пяти объёмов'}
function reports(){
 return panel('Экспорт отчётов',table(['Документ','Форматы'],Object.entries(reportNames).map(([k,t])=>[t,r.error&&k!='experiment'&&!(k=='recipe'&&r.needs.length)?'Нет расчёта':`<div class="row">${['pdf','xlsx','csv'].map(fmt=>btn('download:'+k+':'+fmt,fmt=='xlsx'?'Excel':fmt.toUpperCase(),'Download')).join('')}</div>`])))+
 '<div id="experiment">Выполняется сравнение…</div>'
}
async function downloadReport(kind,fmt){
 try{
   const res=await fetch(`/api/report/${kind}/${fmt}?version=${version}`)
   if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail||'Не удалось сформировать отчёт.')
   const a=document.createElement('a')
   a.href=URL.createObjectURL(await res.blob())
   a.download=`FormulaCost-${kind}.${fmt}`
   a.click()
   setTimeout(()=>URL.revokeObjectURL(a.href),10000)
 }catch(e){toast(e.message)}
}
async function runExperiment(){
 const requestedVersion=version
 try{
 const results=experiment||await api('experiment?version='+version)
 if(!$('#experiment')||requestedVersion!==version)return
 experiment=results
 $('#experiment').innerHTML=panel('Эксперимент',table(['Объём','Вручную','По цене','Оптимум','Экономия','Излишек','Время MILP'],results.map(x=>x.error?[num(x.n),esc(x.error)]:[num(x.n),rub(x.plans.manual.total),rub(x.plans.cheap.total),rub(x.plan.total),rub(x.saving),remains(x.plan),num(x.plan.ms,3)+' мс'])),btn('slides','Защита','Presentation','primary'),'Одинаковые начальные остатки, без ограничения бюджета. Время одного запуска.')
 }catch(e){if($('#experiment')&&requestedVersion===version)$('#experiment').innerHTML=warn(e.message)}
}
function settings(){
 return panel('Оформление',hint('Тема сохраняется на этом компьютере.'),btn('theme','Сменить тему','Moon'))+
 panel('Данные проекта',hint('База SQLite находится в папке data. Сохраните копию перед переносом проекта.'),btn('info','Об источниках','Info'))+
 panel('Режим работы',hint('Маркировка демонстрационных данных в шапке. Отключайте её только после замены условных значений.'),btn('demo',d.demo?'Убрать пометку':'Включить пометку','Database'))+
 panel('Архив',hint('Копия текущего состояния в JSON. Восстановление заменит текущие справочники и настройки.'),`<div class="row">${btn('backup','Скачать','Download')}${btn('restore','Восстановить','Archive')}<input type="file" id="backup" accept=".json" hidden></div>`)
}
function help(){
 return panel('Как составить план',`<article><ol>
 <li>В разделе «Ингредиенты» укажите учётные цены. На складе проверьте остатки и сроки годности.</li><li>Создайте поставщиков и добавьте предложения. Отметьте предпочтительные для ручного плана. Нулевой лимит отключает предложение.</li>
 <li>Создайте продукт и выберите его в верхней строке. В рецептуре укажите расход на одну единицу в граммах, миллилитрах или штуках.</li>
 <li>Введите затраты за период в разделе «Финансы». Нажмите на объём вверху, чтобы изменить партию и бюджет закупки.</li>
 <li>Откройте «Оптимизация». Программа учитывает доставку один раз для каждого поставщика. План не оформляет заказ и не списывает запасы.</li>
 <li>Сравните варианты в «Сценариях». В «Отчётах» можно скачать документы или запустить показ для защиты. Для резервной копии откройте настройки.</li></ol></article>`,btn('info','Источники','Info'))+
 panel('Что входит в себестоимость',hint('Суммарные расходы делятся на весь объём партии. Считаем, что продан весь выпуск. Неизрасходованная часть новых фасовок остаётся на складе. Складское сырьё оценивается по учётной цене, докупленное — по средневзвешенной. Налог и комиссия считаются от выручки.'))
}
