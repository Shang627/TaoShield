'use strict';
const video = document.querySelector('video');
const chapters = [...document.querySelectorAll('.chapters button')];
function markChapter() {
  const active = chapters.filter(b => Number(b.dataset.start) <= video.currentTime).at(-1);
  chapters.forEach(b => {
    if (b === active) b.setAttribute('aria-current', 'true');
    else b.removeAttribute('aria-current');
  });
}
chapters.forEach(b => b.addEventListener('click', () => {
  video.currentTime = Number(b.dataset.start);
  video.play().catch(() => video.focus());
  markChapter();
}));
video.addEventListener('timeupdate', markChapter);
markChapter();
