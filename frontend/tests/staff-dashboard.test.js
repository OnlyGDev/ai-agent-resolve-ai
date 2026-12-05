import test from 'node:test'
import assert from 'node:assert/strict'
import { canView, dataFor, getPage, getPeriod, isOverdue, AS_OF } from '../src/staff/dashboardData.js'
test('staff route matching does not catch customer or Django admin routes',()=>{
  for(const path of ['/','/admin/','/cart','/login','/staffing','/staff/deep/finance']) assert.equal(getPage(path),null)
  assert.equal(getPage('/staff/'),'overview')
  assert.equal(getPage('/staff/finance'),'finance')
  assert.equal(getPeriod('constructor'),'7')
})
test('forbidden direct requests never receive sensitive fields or rows',()=>{
  for(const actor of ['support','marketing','technical','constructor',null]) {
    assert.equal(canView(actor,'finance'),false)
    assert.deepEqual(dataFor(actor,'finance','7'),{state:'denied'})
  }
  assert.equal(dataFor('marketing','orders','7').state,'denied')
  assert.equal(dataFor('technical','support','7').state,'denied')
  assert.equal(dataFor('super','finance','7').state,'success')
})
test('role-scoped payloads omit unauthorized revenue and customer data',()=>{
  const service=dataFor('support','orders','7').rows
  assert.ok(service.length)
  assert.ok(service.every(x=>!('amount' in x)))
  assert.ok(!('sales' in dataFor('technical','overview','7')))
  assert.equal(dataFor('marketing','marketing','7').rows.every(x=>!('id' in x)),true)
  assert.ok(dataFor('super','orders','7').rows.every(x=>Number.isFinite(x.amount)))
})
test('snapshot filters match KPIs and stay consistent across periods',()=>{
  const cards=dataFor('super','overview','7').cards
  const overdue=dataFor('super','orders','30','overdue')
  const open=dataFor('super','support','14','open')
  assert.equal(overdue.rows.length,cards.find(x=>x.quick==='overdue').value)
  assert.ok(overdue.rows.every(isOverdue))
  assert.equal(open.rows.length,cards.find(x=>x.quick==='open').value)
  assert.ok(open.rows.every(x=>x.status!=='Closed'))
  assert.equal(isOverdue({status:'Processing',estimate:AS_OF}),false)
  assert.equal(isOverdue({status:'Processing',estimate:null}),false)
  assert.equal(isOverdue({status:'Delivered',estimate:AS_OF-1}),false)
})
test('period and chart totals agree with order and sales data',()=>{
  const overview=dataFor('super','overview','7')
  assert.equal(overview.trend.length,7)
  assert.equal(dataFor('super','overview','30').trend.length,30)
  assert.equal(overview.trend.reduce((sum,x)=>sum+x.value,0),dataFor('super','finance','7').sales)
  assert.ok(dataFor('super','orders','30').rows.length>dataFor('super','orders','7').rows.length)
})

test('staff navigation stays in place but preserves standard browser link actions',async()=>{
  const {isStaffNavigation}=await import('../src/staff/staffNavigation.js')
  const origin='http://localhost:5173/staff'
  const link=(href,opts={})=>({href,target:'',hasAttribute:()=>false,...opts})
  const click={button:0}
  for(const href of ['/staff','/staff/support?filter=open']) assert.equal(isStaffNavigation(click,link(href),origin),true)
  for(const href of ['/','/staffing','#ops-main','https://another.test/staff']) assert.equal(isStaffNavigation(click,link(href),origin),false)
  for(const key of ['metaKey','ctrlKey','shiftKey','altKey','defaultPrevented']) assert.equal(isStaffNavigation({...click,[key]:true},link('/staff/orders'),origin),false)
  assert.equal(isStaffNavigation({button:1},link('/staff/orders'),origin),false)
  assert.equal(isStaffNavigation(click,link('/staff/orders',{target:'_blank'}),origin),false)
  assert.equal(isStaffNavigation(click,link('/staff/orders',{hasAttribute:()=>true}),origin),false)
})
