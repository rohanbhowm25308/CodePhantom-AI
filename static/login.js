/* CODEPHANTOM AI / Dual-Realm authentication.
   Only presentation changed: registration and login retain the original endpoints. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const shell = $('authShell');
  const signIn = $('signinScreen');
  const signUp = $('signupScreen');
  const sceneSignIn = document.querySelector('.scene-signin');
  const sceneSignUp = document.querySelector('.scene-signup');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const switchButtons = [...document.querySelectorAll('[data-switch-to]')];
  let busy = false;
  let changing = false;
  let mode = 'signin';

  function clearPasswords(form) {
    form.querySelectorAll('input[type=password], input[data-password-visible]').forEach(input => {
      input.value = '';
      input.type = 'password';
      delete input.dataset.passwordVisible;
    });
    form.querySelectorAll('[data-password-for]').forEach(button => {
      button.textContent = 'Show';
      button.setAttribute('aria-label', 'Show password');
    });
  }

  function syncAccessibility() {
    const isSignup = mode === 'signup';
    signIn.inert = isSignup;
    signUp.inert = !isSignup;
    signIn.setAttribute('aria-hidden', String(isSignup));
    signUp.setAttribute('aria-hidden', String(!isSignup));
    sceneSignIn.inert = isSignup;
    sceneSignUp.inert = !isSignup;
    sceneSignIn.setAttribute('aria-hidden', String(isSignup));
    sceneSignUp.setAttribute('aria-hidden', String(!isSignup));
    document.title = 'CODEPHANTOM AI | ' + (isSignup ? 'Create account' : 'Sign in');
  }

  function setSwitchDisabled(disabled) {
    switchButtons.forEach(button => { button.disabled = disabled; });
  }

  function switchMode(nextMode) {
    if ((nextMode !== 'signin' && nextMode !== 'signup') || nextMode === mode || changing || busy) return;
    changing = true;
    setSwitchDisabled(true);

    const fromEmail = $(mode === 'signin' ? 'loginEmail' : 'registerEmail').value.trim();
    const toEmail = $(nextMode === 'signin' ? 'loginEmail' : 'registerEmail');
    if (fromEmail && !toEmail.value) toEmail.value = fromEmail;
    clearPasswords($(mode === 'signin' ? 'loginForm' : 'registerForm'));
    $('loginMessage').textContent = '';
    $('registerMessage').textContent = '';

    mode = nextMode;
    syncAccessibility();
    shell.dataset.mode = nextMode;
    if (!reduceMotion.matches) {
      // Restart the light-wipe/3D fold when moving in either direction.
      shell.classList.remove('is-transitioning');
      void shell.offsetWidth;
      shell.classList.add('is-transitioning');
    }

    const complete = () => {
      shell.classList.remove('is-transitioning');
      changing = false;
      setSwitchDisabled(false);
      (nextMode === 'signin' ? $('loginEmail') : $('registerEmail')).focus({ preventScroll: true });
    };
    if (reduceMotion.matches) complete();
    else window.setTimeout(complete, 880);
  }

  switchButtons.forEach(button => button.addEventListener('click', () => switchMode(button.dataset.switchTo)));

  document.querySelectorAll('[data-password-for]').forEach(button => {
    button.addEventListener('click', () => {
      const field = $(button.dataset.passwordFor);
      const show = field.type === 'password';
      field.type = show ? 'text' : 'password';
      if (show) field.dataset.passwordVisible = 'true';
      else delete field.dataset.passwordVisible;
      button.textContent = show ? 'Hide' : 'Show';
      button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      field.focus({ preventScroll: true });
    });
  });

  const signupPassword = $('registerPassword');
  signupPassword.addEventListener('input', () => {
    const value = signupPassword.value;
    const score = !value ? 0 : Math.min(4,
      Number(value.length >= 8) + Number(value.length >= 12) +
      Number(/[A-Z]/.test(value) && /[a-z]/.test(value)) +
      Number(/\d/.test(value) && /[^a-zA-Z0-9]/.test(value))
    );
    $('strengthFill').style.width = (score * 25) + '%';
  });

  async function submitAuth(kind) {
    if (busy || changing) return;
    const register = kind === 'register';
    const form = $(register ? 'registerForm' : 'loginForm');
    const email = $(register ? 'registerEmail' : 'loginEmail').value.trim();
    const password = $(register ? 'registerPassword' : 'loginPassword').value;
    const message = $(register ? 'registerMessage' : 'loginMessage');
    const submit = $(register ? 'registerSubmit' : 'loginSubmit');
    message.textContent = '';
    if (register && (password.length < 8 || password !== $('registerConfirm').value)) {
      message.textContent = 'Use at least 8 characters and matching passwords.';
      if (password !== $('registerConfirm').value) $('registerConfirm').focus({preventScroll:true});
      return;
    }
    if (!form.reportValidity()) return;

    busy = true;
    submit.disabled = true;
    setSwitchDisabled(true);
    try {
      const response = await fetch('/api/auth/' + kind, {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Requested-With': 'codephantom'},
        body: JSON.stringify({email, password})
      });
      let data;
      try {data = await response.json();} catch (_err) {throw new Error('Unexpected server response. Try again.');}
      if (!response.ok || !data.user) throw new Error(data.error || 'Authentication failed.');
      window.location.replace('/');
    } catch (error) {
      message.textContent = error.message || 'Connection failed. Please try again.';
    } finally {
      busy = false;
      submit.disabled = false;
      setSwitchDisabled(false);
    }
  }

  $('loginForm').addEventListener('submit', event => {event.preventDefault();void submitAuth('login');});
  $('registerForm').addEventListener('submit', event => {event.preventDefault();void submitAuth('register');});

  // A direct link may open the registration state without bypassing authentication.
  if (new URLSearchParams(window.location.search).get('mode') === 'signup') {
    mode = 'signup';
    shell.dataset.mode = 'signup';
  }
  syncAccessibility();
})();

/* Decorative movement only: never intercepts pointer/keyboard input. */
(() => {
  const bg = document.querySelector('.phantom-bg');
  const embers = document.getElementById('phantomEmbers');
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  if (!bg || !embers || reduceMotion.matches) return;
  // Fixed, deterministic distribution keeps the visual stable across reloads.
  for (let i=0;i<23;i++) {
    const particle = document.createElement('i');
    particle.className='phantom-ember';
    const random = (n) => ((Math.sin(n*127.1+33.4)*43758.5453)%1+1)%1;
    particle.style.setProperty('--x', (random(i+1)*100).toFixed(1)+'%');
    particle.style.setProperty('--size', (1.3+random(i+71)*2.7).toFixed(1)+'px');
    particle.style.setProperty('--duration', (10+random(i+16)*17).toFixed(1)+'s');
    particle.style.setProperty('--delay', (-random(i+39)*26).toFixed(1)+'s');
    particle.style.setProperty('--drift', ((random(i+95)-.5)*170).toFixed(1)+'px');
    particle.style.setProperty('--rot', ((random(i+15)-.5)*90).toFixed(1)+'deg');
    embers.appendChild(particle);
  }
  let pointerX=0,pointerY=0,currentX=0,currentY=0,frame=0;
  window.addEventListener('pointermove', (event)=>{
    if(event.pointerType === 'touch') return;
    pointerX=(event.clientX/window.innerWidth-.5)*28;
    pointerY=(event.clientY/window.innerHeight-.5)*18;
    if(!frame) frame=requestAnimationFrame(animate);
  }, {passive:true});
  function animate(){
    currentX += (pointerX-currentX)*.055;
    currentY += (pointerY-currentY)*.055;
    bg.style.setProperty('--mx',currentX.toFixed(2)+'px');
    bg.style.setProperty('--my',currentY.toFixed(2)+'px');
    if(Math.abs(pointerX-currentX)+Math.abs(pointerY-currentY)>.12) frame=requestAnimationFrame(animate);
    else frame=0;
  }
})();
