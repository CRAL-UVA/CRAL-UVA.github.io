---
title: Humanoid Robot Autonomy
permalink: /humanoid-robot-autonomy/
description: Research at CRΔL on humanoid robot autonomy.
---

<div class="rl-title">
  <span class="rl-sub">Research</span>
  <h2>Humanoid Robot Autonomy</h2>
</div>

<div class="rl-lede" markdown="0">
<p> It's an exciting time to be doing research in generalized autonomy for humanoid robotics. The following are some of the open problems CRΔL is focusing on:</p>

<ol class="rl-open">
  <li><span class="rl-q">Human-Robot-Environment Co-optimization.</span> While necessary as a key component, physical AI alone is insufficient for autonomous humanoid robots, particularly when the environment is unstructured, messy, and complex. Going forwards, we will need to co-optimize the robot&rsquo;s environment in parallel with its autonomy.</li>

  <li><span class="rl-q">Generalizable autonomy in open worlds.</span> We're interested in intelligent autonomy that works in messy, unstructured, everyday human environmnets. We're approaching this goal by reducing the sim2real gap in both the policy training as well as in the training environments. More critically, our end goal is to  integrate this intelligence into the control layer.</li>

  <li><span class="rl-q">Agile whole body feedback-control.</span> Wheeled robots are easier to control since the action space is two-dimensional. Humanoid robots are not only high-dimensional, but also underactuated. Therefore, in addition to motion planning, one must also solve whole body control problems with feedback.</li>


  <li><span class="rl-q">Multi-robot collaboration with humanoid robots.</span> Can multiple humanoid robots collaborate autonomously on difficult tasks? Can they coordinate and resolve conflicts? Do the benefits of expanded mobility capabilities of a single humanoid exponentially multiply when multiple of them work together?</li>

</ol>
</div>

<div class="rl-section" id="projects">
<span class="rl-kicker">In progress</span>
<h3>Projects</h3>

<div class="rl-projects">
  <article class="rl-proj">
    <h4 class="rl-proj-name">SplatSlopes: A Real2Sim2Real RGB-D Test-Time Training Framework for Humanoid Locomotion on Challenging Terrain</h4>
    <span class="rl-proj-venue">Under Review</span>

    <div class="rl-split">
      <figure>
        <figcaption>Simulation</figcaption>
        <video class="rl-proj-video" src="{{ '/media/splatslopes-sim.mp4' | relative_url }}"
               poster="{{ '/media/splatslopes-sim-poster.jpg' | relative_url }}"
               width="1920" height="1080" controls loop muted playsinline preload="none"
               aria-label="In a simulated grassy scene never used for fine-tuning, the base policy on the left drifts sideways and falls, while the fine-tuned policy on the right reaches the goal."></video>
      </figure>
      <figure>
        <figcaption>Real world</figcaption>
        <video class="rl-proj-video" src="{{ '/media/splatslopes-real.mp4' | relative_url }}"
               poster="{{ '/media/splatslopes-real-poster.jpg' | relative_url }}"
               width="1920" height="1080" controls loop muted playsinline preload="none"
               aria-label="On a real grassy slope, the humanoid running the base policy on the left falls, while the one running the fine-tuned policy on the right keeps walking."></video>
      </figure>
    </div>

    <p>We turn RGB video of a real outdoor scene into a 3D Gaussian Splatting digital twin, with terrain properties read off the splat, and fine-tune a humanoid locomotion policy inside it at test time. In both clips the base policy is on the left and the fine-tuned one on the right, and the simulated scene was never used for fine-tuning. Across policies, embodiments, and environments, fine-tuning raises success rate by 23 percentage points.</p>

    <div class="rl-btns">
      <a class="rl-btn" href="https://aneeshc12.github.io/SplatSlopes/"><i class="fa fa-github" aria-hidden="true"></i>Code</a>
      <a class="rl-btn" href="https://arxiv.org/abs/2612.03074"><i class="fa fa-file-text-o" aria-hidden="true"></i>Preprint</a>
      <a class="rl-btn" href="https://aneeshc12.github.io/SplatSlopes/"><i class="fa fa-globe" aria-hidden="true"></i>Project page</a>
      <a class="rl-btn" href="https://aneeshc12.github.io/SplatSlopes/#video"><i class="fa fa-film" aria-hidden="true"></i>Full video</a>
    </div>
  </article>

  <article class="rl-proj">
    <h4 class="rl-proj-name">BOLT: Behavior Mode Learning Without Retraining Controllers for Heterogeneous Robots in Highly Unstructured Environments</h4>
    <span class="rl-proj-venue">Under Review</span>

    <div class="rl-split">
      <figure>
        <figcaption>Simulation</figcaption>
        <video class="rl-proj-video" src="{{ '/media/bolt-sim.mp4' | relative_url }}"
               poster="{{ '/media/bolt-sim-poster.jpg' | relative_url }}"
               width="1920" height="1080" controls loop muted playsinline preload="none"
               aria-label="In simulation, a humanoid robot chooses to crawl, goes under a low barrier and across a dark room, and reaches two people."></video>
      </figure>
      <figure>
        <figcaption>Real world</figcaption>
        <video class="rl-proj-video" src="{{ '/media/bolt-real.mp4' | relative_url }}"
               poster="{{ '/media/bolt-real-poster.jpg' | relative_url }}"
               width="1920" height="1080" controls loop muted playsinline preload="none"
               aria-label="Four views of a real Unitree G1 crawling under a table with the lights on and off, under a higher table, and through a narrow gap, then standing back up."></video>
      </figure>
    </div>

    <p>Retraining a controller makes it more robust, but it cannot give a robot a behavior it never learned &mdash; a heavily retrained walking policy still fails at an overhang. BOLT matches what the robot sees, and what its body can do, against a library of behavior modes, so crouching, crawling, and sidestepping get picked in real time without touching the controller underneath. In both clips it chooses to crawl; the real robot is a Unitree G1.</p>

    <div class="rl-btns">
      <a class="rl-btn" href="https://github.com/vigneshrl/BOLT"><i class="fa fa-github" aria-hidden="true"></i>Code</a>
      <a class="rl-btn" href="https://arxiv.org/abs/2612.03153"><i class="fa fa-file-text-o" aria-hidden="true"></i>Preprint</a>
      <a class="rl-btn" href="https://autonavbot.github.io/BOLT/"><i class="fa fa-globe" aria-hidden="true"></i>Project page</a>
      <a class="rl-btn" href="https://youtu.be/NSWx2fQFPiY"><i class="fa fa-film" aria-hidden="true"></i>Full video</a>
    </div>
  </article>
</div>
</div>

{% include research-nav.html label="More research at CRΔL" %}

{% include project-clips.html %}

