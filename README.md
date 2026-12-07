<div align="center">

# On Akshat Bhaskar

<em>A short note, with the proofs left in the repositories.</em>

<a href="https://akshatb.com">akshatb.com</a> &nbsp;·&nbsp; <a href="mailto:bhaskarakshat22@gmail.com">bhaskarakshat22@gmail.com</a>

</div>

**Abstract.** I love building things and dragging good ideas out into the open where people can use them. On this page that mostly means mathematics that compiles: an exchange matching engine, a Monte Carlo option pricer, and a website for teaching olympiad problems. Away from the compiler I like talking about economics, mathematics, public policy, anthropology and philosophy.

<p align="center">
  <a href="https://github.com/aksbhaskar/mc_pricing"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/paths-dark.svg"><img src="assets/paths-light.svg" width="880" alt="Simulated geometric Brownian motion paths fanning out from a common start, with the distribution of their terminal values on the right."></picture></a>
  <br>
  <sub><b>Figure 1.</b> Sample paths of $dS_t = (r-q)\,S_t\,dt + \sigma S_t\,dW_t$, and where they end up. The careful version is in <a href="https://github.com/aksbhaskar/mc_pricing">mc_pricing</a>.</sub>
</p>

## 1. Results

**Lemma 1** ([limit-order-book](https://github.com/aksbhaskar/limit-order-book)). *A market can be replayed exactly.*<br>
A C++20 limit order book and matching engine with price-time priority, a deterministic event-replay layer, a seeded synthetic market, two market-making strategies and a backtester.<br>
*Proof.* Same seed, same book. See the tests. ∎

**Lemma 2** ([mc_pricing](https://github.com/aksbhaskar/mc_pricing)). *The simulation agrees with the formula, within its own error bars.*<br>
Monte Carlo pricing of European options under Black–Scholes–Merton, with antithetic and control variates, a confidence interval on every estimate, pathwise and finite-difference Greeks, and an implied-volatility solver.<br>
*Proof.* $\hat{V}_N \to V$ as $N \to \infty$, and the closed form keeps it honest. ∎

**Conjecture 3** ([project-fermat](https://github.com/aksbhaskar/project-fermat)). *A good teacher changes a student's relationship with mathematics.*<br>
The website of Project Fermat, a volunteer initiative I started with Ishaan Harish to teach olympiad mathematics to middle-school students in underserved schools across Delhi NCR. Static HTML and CSS, no JavaScript.<br>
*Proof.* In progress, one classroom at a time.

**Remark** ([fomo-misinformation-study](https://github.com/aksbhaskar/fomo-misinformation-study)). A survey study, in R, testing whether fear of missing out and conscientiousness interact to predict who shares financial misinformation.

## 2. Marginalia

> I have discovered a truly marvellous README for this profile, which this margin is too narrow to contain. The rest of it lives at [akshatb.com](https://akshatb.com).

<p align="center">
  <a href="https://akshatb.com/alternate"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/pond-dark.gif"><img src="assets/pond-light.gif" width="448" alt="An ASCII koi pond. Click to visit it and feed the koi."></picture></a>
  <br>
  <sub><b>Figure 2.</b> A koi pond, in ASCII. Click it to feed the koi.</sub>
</p>
