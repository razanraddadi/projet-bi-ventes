(function(){
  var t=localStorage.getItem('dv-theme')||'light';
  document.documentElement.setAttribute('data-theme',t);
  document.addEventListener('DOMContentLoaded',function(){
    document.querySelectorAll('[data-theme-toggle]').forEach(function(b){
      b.addEventListener('click',function(){
        var n=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
        document.documentElement.setAttribute('data-theme',n);
        localStorage.setItem('dv-theme',n);
      });
    });
  });
})();

document.addEventListener('DOMContentLoaded',function(){
  var s=document.getElementById('side'),b=document.getElementById('side-toggle');
  if(s&&b){
    if(sessionStorage.getItem('mini')==='1')s.classList.add('mini');
    b.addEventListener('click',function(){
      s.classList.toggle('mini');
      sessionStorage.setItem('mini',s.classList.contains('mini')?'1':'0');
    });
  }
  document.querySelectorAll('.flash').forEach(function(f){
    setTimeout(function(){f.style.transition='opacity .4s';f.style.opacity='0';
      setTimeout(function(){f.remove();},400);},4500);
  });
});

function eyeToggle(){
  var f=document.getElementById('password');
  if(f)f.type=f.type==='password'?'text':'password';
}

function toast(msg){
  var w=document.getElementById('toast-w');
  if(!w){w=document.createElement('div');w.id='toast-w';w.className='toast-w';document.body.appendChild(w);}
  var d=document.createElement('div');d.className='toast ok';d.textContent=msg;
  w.appendChild(d);requestAnimationFrame(function(){d.classList.add('on');});
  setTimeout(function(){d.classList.remove('on');setTimeout(function(){d.remove();},300);},3000);
}

function escapeHtml(s){
  return String(s).replace(/[&<>"']/g,function(c){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
  });
}
