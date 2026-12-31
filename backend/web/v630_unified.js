/* UI grouping only — move nodes, preserve existing listeners and permissions. */
(()=>{
  'use strict';
  function organizeMore(){
    const grid=document.querySelector('#view-more .more-grid');
    if(!grid||grid.dataset.v630Grouped)return;
    grid.dataset.v630Grouped='1';
    const groups=[
      ['Account',['[data-more-view="me"]','#shieldMore5']],
      ['Q tools',['#lifeMore6','[data-more-view="trust"]']],
      ['Business & activity',['#networkerMoreCard','#v2134MoreInbox','[data-more-view="business"]','[data-more-view="activity"]','[data-more-view="money"]','[data-more-view="updates"]','#qAdminMoreCard']],
      ['Support & app',['#v2123SupportMore','#moreAndroidDownloadBtn']]
    ];
    for(const [title,selectors] of groups){
      const section=document.createElement('section');section.className='v630-group';
      const heading=document.createElement('h3');heading.textContent=title;section.append(heading);
      for(const selector of selectors){const node=grid.querySelector(selector);if(node)section.append(node)}
      grid.append(section);
    }
    // Any newly added or unknown card remains accessible; no role-based changes.
    const n=grid.querySelector('#v2137Panel');if(n)grid.append(n);
  }
  function init(){organizeMore();document.getElementById("v630AdminBack")?.addEventListener("click",()=>window.setView?.("more"))}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
