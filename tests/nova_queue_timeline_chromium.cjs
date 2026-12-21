'use strict';
// Run with Playwright available on Node's module path. CHROMIUM_EXECUTABLE
// optionally selects an existing Chromium. Exercised with a controlled Wails
// bridge; this is not native Windows scheduling verification.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');

(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE});
 try {
  for(const v2 of [false,true]){
   const page=await browser.newPage({viewport:{width:v2?1280:800,height:720}});
   await page.addInitScript(v2=>{
    const state={
     queues:[{id:'proof',name:'Night transfers',weeklySchedule:{weekdays:[1,3],timeZone:'UTC',localTime:'23:55',endLocalTime:'00:15'}}],
     items:[],version:'0.5.39',settings:{concurrency:3,segments:4,interfaces:[],networkMode:'system'}
    };
    window.saved=[];
    const schedule=async (...args)=>window.saved.push(args);
    window.go={main:{App:{State:async()=>state,SetQueueConcurrency:async()=>{},SetQueueRetryLimit:async()=>{},ScheduleQueueWeekly:schedule,ScheduleQueueWindow:schedule,CreateQueue:async()=>{}}}};
    if(v2) document.addEventListener('DOMContentLoaded',()=>{
     document.documentElement.dataset.interfaceDesign='v2';
     window.dispatchEvent(new Event('ywd:design-v2'));
    });
   },v2);
   await page.goto(pathToFileURL(path.resolve(__dirname,'../frontend/dist/index.html')).href);
   await page.locator('#open-named-queues').click();
   await page.locator('.queue-overview-card-open').click();
   if(await page.locator('#queue-tab-schedule').isVisible())await page.locator('#queue-tab-schedule').click();
   await page.locator('#queue-timeline-next').waitFor();
   const start=page.getByRole('slider',{name:'Start time',exact:true});
   const stop=page.getByRole('slider',{name:'Stop time',exact:true});
   assert.equal(await page.locator('.queue-timeline-band:visible').count(),2);
   const beginTime=page.locator('#queue-time'),endTime=page.locator('#queue-end-time');
   const originalDate=await page.locator('#queue-date').inputValue();
   const activeBand=page.getByRole('slider',{name:'Move scheduled interval'});
   await activeBand.scrollIntoViewIfNeeded();
   const shiftBoth=async(index)=>{
    const segment=await page.locator('.queue-timeline-band:visible').nth(index).boundingBox();
    const track=await page.locator('.queue-timeline-track').boundingBox();
    const x=segment.x+segment.width/2,y=segment.y+segment.height/2;
    await page.mouse.move(x,y);await page.mouse.down();
    await page.mouse.move(x+(index===0?-1:1)*track.width/4,y);
    assert.equal(await beginTime.inputValue(),index===0?'17:55':'05:55');
    assert.equal(await endTime.inputValue(),index===0?'18:15':'06:15');
    assert.equal(await page.locator('.queue-timeline-band:visible').count(),1);
   };
   await shiftBoth(0);
   await page.keyboard.press('Escape');await page.mouse.up();
   assert.equal(await beginTime.inputValue(),'23:55');
   assert.equal(await endTime.inputValue(),'00:15');
   await page.locator('.queue-timeline-track').evaluate(track=>{
    track.addEventListener('gotpointercapture',event=>track.dataset.testPointer=event.pointerId,{once:true});
   });
   await shiftBoth(1);
   await page.locator('.queue-timeline-track').evaluate(track=>{
    const pointerId=Number(track.dataset.testPointer);
    if(!pointerId)throw new Error('No captured pointer to cancel');
    track.dispatchEvent(new PointerEvent('pointercancel',{bubbles:true,pointerId}));
   });
   await page.mouse.up();
   assert.equal(await beginTime.inputValue(),'23:55');
   assert.equal(await endTime.inputValue(),'00:15');
   await shiftBoth(1);
   await page.mouse.up();
   assert.equal(await beginTime.inputValue(),'05:55');
   assert.equal(await endTime.inputValue(),'06:15');
   await activeBand.press('Home');
   assert.equal(await beginTime.inputValue(),'00:00');
   assert.equal(await endTime.inputValue(),'00:20');
   await activeBand.press('ArrowLeft');
   assert.equal(await beginTime.inputValue(),'23:59');
   assert.equal(await endTime.inputValue(),'00:19');
   assert.equal(await page.locator('#queue-date').inputValue(),originalDate);
   await start.press('End');
   assert.equal(await start.getAttribute('aria-valuetext'),'23:59');
   await stop.press('Home');
   await stop.press('ArrowRight');
   assert.equal(await stop.getAttribute('aria-valuetext'),'00:01');
   await stop.press('PageUp');
   const stopTime=page.locator('#queue-end-time');
   assert.equal(await stopTime.inputValue(),'01:01');
   await page.evaluate(()=>document.documentElement.dir='rtl');
   await stop.scrollIntoViewIfNeeded();
   const drag=async()=>{
    const handle=await stop.boundingBox();
    const track=await page.locator('.queue-timeline-track').boundingBox();
    const x=handle.x+handle.width/2,y=handle.y+handle.height/2;
    await page.mouse.move(x,y);
    await page.mouse.down();
    await page.mouse.move(x+track.width/4,y);
    assert.equal(await stopTime.inputValue(),'07:01');
   };
   await drag();
   await page.keyboard.press('Escape');
   await page.mouse.up();
   assert.equal(await stopTime.inputValue(),'01:01');
   assert.equal(await page.locator('#queues-dialog').evaluate(e=>e.open),true);
   await drag();
   await page.mouse.up();
   assert.equal(await stopTime.inputValue(),'07:01');
   await start.press('Home');
   await stop.press('Home');
   assert.equal(await page.locator('.queue-timeline-band:visible').count(),0);
   assert.equal(await start.getAttribute('aria-valuetext'),'00:00');
   assert.equal(await stop.getAttribute('aria-valuetext'),'00:00');
   assert.notEqual((await start.boundingBox()).y,(await stop.boundingBox()).y);
   await page.locator('#queue-start-enabled').uncheck();
   assert.equal(await start.count(),0);
   assert.equal(await stop.count(),1);
   assert.deepEqual(await page.evaluate(()=>window.saved),[]);
   await page.locator('#queue-set').click();
   assert.deepEqual(await page.evaluate(()=>window.saved),[
    ['proof',{localTime:'',endLocalTime:'00:00',weekdays:[1,3],timeZone:'UTC'}]
   ]);
   console.log(v2?'V2: passed':'Original: passed');
   await page.close();
  }
 } finally {
  await browser.close();
 }
})().catch(err=>{console.error(err);process.exitCode=1;});
