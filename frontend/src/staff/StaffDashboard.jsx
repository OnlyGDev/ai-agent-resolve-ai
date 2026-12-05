import { useBackdropDismiss } from '../useBackdropDismiss.js'
import { useEffect, useRef, useState } from 'react'
import { isStaffNavigation } from './staffNavigation.js'
import { AS_OF, canView, dataFor, date, getPage, getPeriod, isOverdue, money, pages, periods, roles } from './dashboardData.js'
import './dashboard.css'

const icons={
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  box:'M12 3 3 7.5v9l9 4.5 9-4.5v-9L12 3Zm0 9L3 7.5m9 4.5 9-4.5M12 12v9M7.5 5.2l9 4.6',
  chat:'M21 11.5c0 4-4 7-9 7-1 0-2-.1-3-.4L4 21l1-4A6 6 0 0 1 3 11.5c0-4 4-7 9-7s9 3 9 7ZM8 11h8',
  trend:'M3 4v16h18M6 15l4-4 4 2 6-7m-5 0h5v5',
  wallet:'M20 8V5H4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h16V8H4a2 2 0 0 1 0-4m16 7h-5a2 2 0 0 0 0 4h5m-4-2h.01',
  team:'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m18 0v-2a4 4 0 0 0-3-4m-5-8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Zm6 0a3 3 0 0 1-2 3',
  code:'m7 6-6 6 6 6m10-12 6 6-6 6m-3-15-4 18',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l3 2',
  star:'m12 3 2.5 5.6 6.1.6-4.5 4 1.3 6-5.4-3.1-5.4 3.1 1.3-6-4.5-4 6.1-.6L12 3Z',
  arrow:'M5 12h14m-6-6 6 6-6 6',
  out:'M6 18 18 6M8 6h10v10',
  spark:'M12 2c1.4 6.9 3.1 8.6 10 10-6.9 1.4-8.6 3.1-10 10-1.4-6.9-3.1-8.6-10-10C8.9 10.6 10.6 8.9 12 2Z',
  menu:'M4 6h16M4 12h16M4 18h16',
  lock:'M6 10h12v10H6zM8 10V7a4 4 0 0 1 8 0v3',
  calendar:'M4 6h16v15H4zM8 3v6m8-6v6M4 11h16',
}
function Icon({name,size=19}) {return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[name] || icons.grid}/></svg>}
const links = (page,period,filter='all') => {
  const params = new URLSearchParams()
  if (period!=='7') params.set('period',period)
  if (filter!=='all') params.set('filter',filter)
  const query=String(params)
  return '/staff'+(page==='overview'?'':'/'+page)+(query?'?'+query:'')
}
const allowedFilters={orders:['all','overdue'],support:['all','open','closed']}
const filterNames={all:'All in period',overdue:'Overdue now',open:'Open now',closed:'Closed'}
const suggestions={
  super:'How did sales, fulfillment and support perform this week?',
  support:'Which open tickets relate to overdue orders?',
  marketing:'Which products drove the most demo sales this week?',
  technical:'Which demo incidents are still open?',
}
function getViewer() {
  try { const saved=sessionStorage.getItem('studio-shop-staff-preview-role'); return Object.hasOwn(roles,saved)?saved:'super' } catch { return 'super' }
}
function Sidebar({page,viewer,period,onClose,mobile=false}) {
  return <aside className={'ops-side'+(mobile?' ops-side-mobile':'')} aria-label="Workspace navigation">
    <a href={links('overview',period)} className="ops-brand"><span><Icon name="spark" size={21}/></span><span><strong>Studio Shop</strong><small>OPERATIONS</small></span></a>
    {mobile && <button type="button" className="ops-side-close" onClick={onClose} aria-label="Close navigation">×</button>}
    <div className="ops-side-rule"/>
    <p className="ops-nav-label">WORKSPACE</p>
    <nav>{Object.entries(pages).filter(([key])=>canView(viewer,key)).map(([key,[label,,icon]])=><a href={links(key,period)} key={key} aria-current={page===key?'page':undefined}><Icon name={icon}/>{label}</a>)}</nav>
    <div className="ops-side-bottom"><div className="ops-side-note"><span className="ops-live-dot"/><div><strong>Demo workspace</strong><small>Synthetic data only</small></div></div>
    <a className="ops-store-link" href="/">View storefront <Icon name="out" size={15}/></a></div>
  </aside>
}
function Trend({trend,title,kind}) {
  const max=Math.max(1,...trend.map(x=>x.value))
  const X=i=>35+i*520/Math.max(1,trend.length-1)
  const Y=v=>148-(v/max)*118
  const points=trend.map(({value},i)=>X(i)+','+Y(value)).join(' ')
  const unit=kind==='money'?money:n=>n
  const labels=[0,Math.floor((trend.length-1)/2),trend.length-1]
  return <section className="ops-panel ops-chart">
    <div className="ops-panel-head"><div><p className="ops-kicker">PERFORMANCE</p><h2>{title}</h2></div><span className="ops-muted ops-chart-label"><span/> Daily totals</span></div>
    <svg className="ops-chart-svg" viewBox="0 0 580 175" role="img" aria-label={title+' daily trend, peak '+unit(max)+' (use Daily values for exact figures)'}>
      <defs><linearGradient id="opsChartFill" x1="0" x2="0" y1="0" y2="1" gradientUnits="objectBoundingBox"><stop offset="0%" stopColor="#83b29b" stopOpacity=".47"/><stop offset="100%" stopColor="#83b29b" stopOpacity=".03"/></linearGradient></defs>
      {[30,69,108,148].map(y=><line key={y} x1="34" x2="556" y1={y} y2={y} stroke="#e6ebe3" strokeDasharray="4 5"/>)}
      <polygon points={'35,148 '+points+' 555,148'} fill="url(#opsChartFill)"/>
      <polyline points={points} fill="none" stroke="#287454" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
      {trend.map(({value,label},i)=><circle key={label} cx={X(i)} cy={Y(value)} r={trend.length>14?2.2:3} fill="#287454"><title>{label}: {unit(value)}</title></circle>)}
      {labels.map((i,j)=><text key={i} x={X(i)} y="169" textAnchor={['start','middle','end'][j]} fontSize="11" fill="#566660">{trend[i].label}</text>)}
    </svg>
    <details className="ops-chart-values"><summary>Daily values</summary><dl>{trend.map(x=><div key={x.label}><dt>{x.label}</dt><dd>{unit(x.value)}</dd></div>)}</dl></details>
  </section>
}
const kindOf=(row,type)=>type==='orders'?(isOverdue(row)?'Overdue':row.status):type==='engineering'?row.state:row.status
function Chip({children}) {return <span className="ops-chip" data-state={children}>{children}</span>}
const subhead={
 orders:'Inspect delivery dates and spot orders that need a follow-up.',
 support:'Review the current queue or filter tickets by their status.',
 marketing:'Compare product performance using store-level demo data.',
 engineering:'See example incidents and which services need attention.',
 finance:'Track simulated checkout totals. This dashboard doesn’t process payments.',
 team:'See workload by team, without rankings or individual performance scores.',
}
function Queue({title,type,rows,period}) {
  return <section className="ops-panel ops-queue">
    <div className="ops-panel-head"><div><p className="ops-kicker">WORK QUEUE</p><h2>{title}</h2></div><a className="ops-link" href={links(type,period,type==='orders'?'overdue':type==='support'?'open':'all')}>View <Icon name="arrow" size={15}/></a></div>
    {!rows.length ? <p className="ops-empty-inline">Nothing to review right now.</p> : <ul>{rows.map(row=><li key={row.id||row.product}><div><strong>{row.product||row.subject||row.title}</strong><small>{row.id||('Orders · '+row.orders)}{row.category&&' · '+row.category}{row.area&&' · '+row.area}</small></div>{row.status||row.state?<Chip>{kindOf(row,type)}</Chip>:<strong>{money(row.sales)}</strong>}</li>)}</ul>}
  </section>
}
const columns={
  orders:[['Order','id'],['Product','product'],['Placed','placed'],['Estimate','estimate'],['Last update','updated'],['Status','status']],
  support:[['Reference','id'],['Issue','subject'],['Category','category'],['Order','order'],['Created','created'],['Status','status']],
  engineering:[['Incident','id'],['Issue','title'],['Service','area'],['Reported','date'],['Severity','severity'],['State','state']],
  marketing:[['Product','product'],['Non-cancelled orders','orders'],['Demo sales','sales']],
  finance:[['Product','product'],['Non-cancelled orders','orders'],['Demo sales','sales']],
  team:[['Team','group'],['Metric','metric'],['Count','value']],
}
function display(x,k,type) {
  if (['status','state'].includes(k)) return <Chip>{kindOf(x,type)}</Chip>
  if (['placed','estimate','created','date','updated'].includes(k)) return date(x[k])
  if (['amount','sales'].includes(k)) return money(x[k])
  return x[k]
}
function WorkTable({page,rows,viewer}) {
  const [index,setIndex]=useState(0)
  const [selected,setSelected]=useState(null)
  const dialog=useRef(null)
  const cols=page==='orders'&&viewer==='super'?[...columns.orders,['Demo amount','amount']]:columns[page]
  if (!rows.length) return <section className="ops-panel ops-empty"><Icon name="box" size={25}/><h2>No records in this view</h2><p>Try a different period or filter.</p></section>
  const limit=8;const count=Math.ceil(rows.length/limit)
  const detail=['orders','support','engineering'].includes(page)
  return <section className="ops-panel ops-table-card">
   <div className="ops-table-scroll" tabIndex={0} role="region" aria-label={pages[page][0]+' records'}>
    <table><thead><tr>{cols.map(([label,key])=><th key={key} scope="col">{label}</th>)}</tr></thead>
    <tbody>{rows.slice(index*limit,(index+1)*limit).map(row=><tr key={row.id||row.product||row.group}>{cols.map(([,key])=><td key={key}>{key==='id'&&detail?<button type="button" className="ops-text-button" onClick={()=>{setSelected(row);dialog.current?.showModal()}}>{row.id}</button>:display(row,key,page)}</td>)}</tr>)}</tbody>
    </table>
   </div>
   <div className="ops-pagination"><span>{index*limit+1}–{Math.min((index+1)*limit,rows.length)} of {rows.length}</span><div><button type="button" disabled={index===0} onClick={()=>setIndex(index-1)}>Previous</button><button type="button" disabled={index+1>=count} onClick={()=>setIndex(index+1)}>Next</button></div></div>
   {detail&&<dialog ref={dialog} className="ops-dialog" aria-labelledby="ops-row-title"><form method="dialog"><button type="submit" className="ops-dialog-close" aria-label="Close record">×</button></form>
    {selected&&<><p className="ops-kicker">SYNTHETIC RECORD</p><h2 id="ops-row-title">{selected.id}</h2><dl>{cols.map(([label,key])=><div key={key}><dt>{label}</dt><dd>{display(selected,key,page)}</dd></div>)}</dl></>}
   </dialog>}
  </section>
}
export default function StaffDashboard() {
  const backdropDismiss = useBackdropDismiss()
 const [locationHref,setLocationHref]=useState(()=>window.location.href)
 const location=new URL(locationHref)
 const params=location.searchParams
 const page=getPage(location.pathname)
 const period=getPeriod(params.get('period'))
 const filter=allowedFilters[page]?.includes(params.get('filter'))?params.get('filter'):'all'
 const [viewer,setViewer]=useState(getViewer)
 const navDialog=useRef(null)
 const aiDialog=useRef(null)
 const main=useRef(null)
 useEffect(()=>{
   const sync=()=>setLocationHref(window.location.href)
   window.addEventListener('popstate',sync)
   return ()=>window.removeEventListener('popstate',sync)
 },[])
 function navigate(href,{replace=false,focus=false}={}) {
   const next=new URL(href,window.location.href)
   if (next.href!==window.location.href) {
     window.history[replace?'replaceState':'pushState'](null,'',next)
     setLocationHref(next.href)
   }
   if (focus) {
     navDialog.current?.close()
     main.current?.focus({preventScroll:true})
     window.scrollTo(0,0)
   }
 }
 function followStaffLink(event) {
   const link=event.target.closest?.('a[href]')
   if (!link || !isStaffNavigation(event,link,window.location.href)) return
   event.preventDefault()
   navigate(link.href,{focus:new URL(link.href).pathname!==location.pathname || Boolean(navDialog.current?.open)})
 }
 const model=dataFor(viewer,page,period,filter)
 const known=typeof page==='string'&&Object.hasOwn(pages,page)
 const setRole=event=>{const value=event.target.value;if (!Object.hasOwn(roles,value)) return
   try { sessionStorage.setItem('studio-shop-staff-preview-role',value) } catch { /* The preview still works for this page. */ }
   if (params.has('filter') && known) navigate(links(page,period),{replace:true})
   setViewer(value)
 }
 const title=known?pages[page][1]:'Page not found'
 return <div className="ops-console" onClick={followStaffLink}>
  <a className="ops-skip" href="#ops-main">Skip to content</a>
  <Sidebar page={page} viewer={viewer} period={period}/>
  <dialog ref={navDialog} className="ops-nav-dialog" aria-label="Staff menu"><Sidebar page={page} viewer={viewer} period={period} mobile onClose={()=>navDialog.current?.close()}/></dialog>
  <div className="ops-shell">
   <header className="ops-top">
    <div className="ops-top-place"><button type="button" className="ops-mobile-toggle" aria-label="Open navigation" onClick={()=>navDialog.current?.showModal()}><Icon name="menu"/></button><strong>Staff workspace</strong><span>/</span><span>{known?pages[page][0]:'Unknown page'}</span></div>
    <div className="ops-controls"><label className="ops-role"><Icon name="lock" size={15}/><span>Preview role</span><select value={viewer} onChange={setRole}>{Object.entries(roles).map(([key,r])=><option key={key} value={key}>{r.label}</option>)}</select></label>
    <button className="ops-ai-button" type="button" onClick={()=>aiDialog.current?.showModal()}><Icon name="spark" size={16}/> Ask Resolve AI</button></div>
   </header>
   <main ref={main} id="ops-main" className="ops-content" tabIndex={-1}>
   {model.state==='denied' ? <section className="ops-panel ops-empty ops-denied"><Icon name={known?'lock':'grid'} size={28}/><h1>{known?'Access denied':'Page not found'}</h1><p>{known?'This page is outside the '+roles[viewer].label+' preview permissions.':'Choose a workspace from the navigation.'}</p><a className="ops-link" href={links('overview',period)}>Back to overview <Icon name="arrow" size={15}/></a></section>:
   <>
    <section className={'ops-hero'+(page==='overview'?'':' ops-hero-compact')}>
      <div className="ops-hero-copy"><p className="ops-hero-badge"><span/> LOCAL PREVIEW</p><h1>{title}</h1><p>{page==='overview'?roles[viewer].line:subhead[page]}</p></div>
      <div className="ops-hero-meta"><label><Icon name="calendar" size={17}/><span className="ops-sr">Reporting period</span><select value={period} onChange={e=>navigate(links(page,e.target.value,filter))}>{Object.entries(periods).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
      <span>{model.snapshot?'Snapshot · '+date(AS_OF)+' WAT':model.range||'Reporting timezone · WAT'}</span></div>
      <svg className="ops-hero-art" viewBox="0 0 260 200" fill="none" aria-hidden="true"><path d="M182 0c8 64 34 90 78 100-44 10-70 36-78 100-8-64-34-90-78-100 44-10 70-36 78-100Z" stroke="#dae9b5"/><path d="M105 0c8 64 34 90 78 100-44 10-70 36-78 100-8-64-34-90-78-100 44-10 70-36 78-100Z" stroke="#dae9b5"/><circle cx="170" cy="100" r="81" stroke="#dae9b5"/></svg>
    </section>
    {page==='overview' ? <>
      <section className="ops-cards" aria-label="Overview metrics">{model.cards.map(card=><a key={card.label} className="ops-card" href={links(card.to,period,card.quick)}><span className="ops-card-top"><span className="ops-card-icon"><Icon name={card.icon}/></span><Icon name="out" size={16}/></span><span className="ops-card-label">{card.label}</span><strong>{card.value}</strong><small>{card.note}</small></a>)}</section>
      <div className="ops-overview-grid"><Trend trend={model.trend} title={model.trendTitle} kind={model.trendKind}/><Queue rows={model.queue} type={model.queueType} title={model.queueTitle} period={period}/></div>
      <p className="ops-footnote"><Icon name="spark" size={16}/> {model.note} <span>·</span> No live data or external actions in this preview.</p>
    </>:<>
      {page==='finance'&&<div className="ops-finance"><div className="ops-panel ops-finance-total"><span className="ops-card-icon"><Icon name="wallet"/></span><p>Demo sales in period</p><strong>{money(model.sales)}</strong><small>Simulated · USD</small></div><Trend trend={model.trend} title="Demo sales" kind="money"/></div>}
      {allowedFilters[page]&&<nav className="ops-filters" aria-label="Filter records">{allowedFilters[page].map(k=><a key={k} href={links(page,period,k)} aria-current={filter===k?'page':undefined}>{filterNames[k]}</a>)}</nav>}
      <WorkTable key={page+viewer+period+filter} page={page} rows={model.rows} viewer={viewer}/>
    </>}
   </>}
   </main>
  </div>
  <dialog ref={aiDialog} className="ops-dialog ops-ai-drawer" {...backdropDismiss} aria-labelledby="ops-ai-title"><form method="dialog"><button type="submit" className="ops-dialog-close" aria-label="Close assistant preview">×</button></form><span className="ops-card-icon"><Icon name="spark"/></span><p className="ops-kicker">PREVIEW · NOT CONNECTED</p><h2 id="ops-ai-title">Ask Resolve AI</h2><p>Example for {roles[viewer].label}:</p><blockquote>{suggestions[viewer]}</blockquote><p className="ops-muted">The staff assistant isn’t connected. No message will be sent.</p></dialog>
 </div>
}

