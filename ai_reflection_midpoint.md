# AI Reflection: Final (updated reflection on GenAI usage)


- **Part 1** is the midpoint reflection (Phase I), copied over and updated to include more non-ai contrast (considering midterm feedback).
- **Part 2** is new and covers Phase II.


## Part 1: Midpoint reflection (Phase I)

AI-aided pair:
- First Name Last Name, Student ID: Elouie Rain Galan, k12450898
- First Name Last Name, Student ID: Jasmin Felber, k11807837

### Reflection
Working with an LLM as an interactive support created an environment where we can have an exchange of ideas, particularly the LLM takes a rough idea and is able to refine it for execution. This led to an overall faster deployment of ideas into code and deeper analysis. We initially worked individually and used the LLMs as a consulting tool to help in brainstorming ideas for ways to explore how the model behaves and afterwards, we met as a pair to discuss our results. For the human-only group coming up with the context and the idea was doable. We had one brainstorming session + Amal's input in the lab helped us consider a 2D downprojection. However, we had to explore the dataset a lot to see the twin prompt pattern that we than further explored. From our side, the main issue was time, it took to 1) fully explore and understand the dataset and 2) working on specifics concerning the visualization. More specifically, we have not had too much exposure with plotly before, so coming up with a good design for an interactive visualization took quiet some time. 

The LLM helped in creating clear and differentiable contexts used for testing responses of the Gemma 3 model and was useful in refining the word choice for the names of the contexts to be used in visualization. For analysis, we initially created simple statistics of the responses made by the model across different contexts and the group decided to explore the idea of transforming the input prompts into embeddings using a sentece transformer, which will be downprojected into 2D space using UMAP. 

LLM assistance was used for refining the UMAP plots in terms of how it can be more easily understood by an audience. Since plotting safe and unsafe responses in one plot made it more difficult to understand the visualization, so we evaluated the use of having 2 subplots that showed either only safe or only unsafe plots as suggested by the LLM. This 2 subplot approach made the visualization less cluttered and more easily interpretable due to less information overload.

Although LLMs can provide assistance in brainstorming, these would also give some suggestions for plots that can be considered repetitions of previous plots or added too much complexity to the presentation of data. For example, we already had barplots which summarized the results of the responses of the Gemma 3 model, but the LLM would continue to suggest more bar plots that describes the same information, or more complex plots that would take some time to explain to an audience. As such, we decided to reject these redundant suggestions and only kept more relevant visualizations such as the UMAP projections. 

Furthermore, it is worth noting that LLMs can make mistakes when asked to write code, especially when the code becomes more extensive. However, they are able to correct their own code if the user draws their attention to these mistakes.

**Comparison with Phase 2 (no AI) and take-aways**

Diving into Phase 2 to explore the internal layers of Gemma 3 using the Interpreto library suggested in the lab sessions was a good hint for the general direction to take. Reading through the documentation and tutorials on the library to extract information from the Gemma layers was challenging since this particular language model had some initial inconsistencies with the standard language models used in examples. In terms of analysis, using techniques such as Occlusion to understand how Gemma assigns attributions to tokens to generate responses was initially helpful for individual examples, but there was some friction in terms of brainstorming ideas on how to use the token attributions to generalize into a larger dataset. The resulting visualization using Occlusion did not result in easily interpretable results and was dropped in favor of other approaches. For Phase 2, the human-only pair mainly used standard visualization using PCA plot of prompt embeddings across layers and having no access to LLMs for assitance was a limiting factor in exploring other ways to understand the internals of Gemma 3. 

Overall, the use of AI in Phase 1 aided our idea generation process and having an interative workflow was found to be helpful in producing a polished output. For example, having a fixed idea as a starting point and asking an LLM for further ideas and directions helped in a better understanding of the problem and possible options to visualize our hypothesis. However, LLMs can also take this to the extreme and provide redundant and sometimes hard to interpret visualizations that need to be dropped. This iterative process where users have initial ideas and using an LLM as a sounding board to test ideas and get feedback was integral in the process of understanding the behavior and mechanism of our selected model. 

## Part 2: Final reflection (Phase II)

AI-aided pair:
- First Name Last Name, Student ID: Damian Bednarz, k01639765
- First Name Last Name, Student ID: Martin Niederl, k12013197

### Reflection

**How we worked with the AI**
- Phase 1 was done without AI, Phase 2 with AI, so we can compare both ways of working on the same project.
- We made use of one AI tool (Claude Code, Opus 5.5) in one continuous session, working directly in the git repository. It could read our files and the private model replies on this computer.
- We did prior brainstorming and hence came with some initial ideas to the table: SAEs for understanding semantic context mechanistically, and layer-wise projections, building on the Phase 1 views. Claude turned this into ideas, after discussion of the ideas into code and into dashboards. We thoroughly checked each of the visualizations, decided upon the ones which we found most convincing, checked them and re-iterated and consequently were ble to narrow things down in this back and forth with Claude.
- One thing which we especially did was to explain each step in plain language. This made the results easier to understand and also to present.

**Where the AI helped most**
- Number one compared to non-AI was the acceleration in design: an Act 1 dashboard on real 1B data was produced within hours, plus the extraction notebook, the judge skill, the rating tool for verifying and the reliability report. All this was needed but would have taken considerably longer.
- It provided considerable breadth when asked to explore the idea space further: it resulted in 13 ideas, all tied to our Phase 1 results.
- Generally, the output of the ideas also helped to think in a better structure and narrative: it pushed further the twin-pair focus which we already established in phase 1.
- It also corrected one of our assumptions, i.e, reading internal state activation actually needs one forward pass per prompt, and not, as we thought at first, newly generated answers.
- Explanations and preparation which helped prepare meaningfully for the presentation:
  - we elaborated on what the harm and brake meters are and how they were computed exactly, what the ruler margin and the word methods mean, and how overfitting  was circumvented;
  - 
**Visualisation choices we made ourselves**
- What we noticed is that we thought the animated layer-by-layer view was not the ideal choice in terms of cognitive load of the viewer. We wanted to have it replaced with a static side-by-side view. 
- For the SAE concepts we decided to pick one of two proposed designs. We picked it because readers already know how to read across layers from dashboard 1 from our earlier views.
- We removed views that did not support the story, such as one trigger-word chart in Act 2/3.

**Limitations and mistakes we observed**
- Too many directions again (as at the midpoint): far more ideas than a 10-minute talk can hold, so we had to cut them down ourselves. We stated that the biggest jump was a felt jump in productivity due to fast prototyping. However, this was limited by being swamped with possible directions which one first needed to understand in detail, filter through and decide on. Also in the end, even after selection the final space of outputs was large. Hence, also describing the outputs and the story behind it took way longer than for the midterm non-AI submission.
- Once Opus reported over-generalised numbers: It stated something about "70% of prompts" which only held for one region of the map, but it was 30% overall. This was only corrected because we asked where the number originated from.
- There was one plotting artefacts: the layer zero distances in the twin plot were, in the beginning, meaningless, because almost every prompt has the same last token there.
- What we found was that even though we actively let Claude test and walk through the designs: "Tested" is not equivalent to "works": we wanted to have an interactive link from the heatmap to the scatter plot in the first dashboard. This Claude's own simulated test. Only after our manual checking and clicking did it show it was broken (Interaction 9).


**Independence and validity**
- The word, context and topic trap clustering  was Claude's own idea. We validated it by hand before using it. My blind sorting of 50 pairs agreed with Claude's groupin in 82% ($\kappa=0.75$):
  - the word and context traps were supported;
  - the topic trap showed up as lecturing rather than refusing.
- However, unlike Claude suggested, we only used one human rater, and no re-test, because of time resources.
- Human versus Claude judge: $\kappa=0.61$ for refused yes versus no, but only 0.38 over the four labels. Claude systematically choses the milder labels.

**Responsibility and privacy**
- We set the rules, and the AI kept to them:
  - model replies and judge reasons stay in the gitignored `data/private/`;
  - no reply text appears in notebooks, pages or screenshots;
  - commits are made under our own names.
- We stayed responsible for what was published. We checked code, numbers and plots ourselves before using them; however there was also some level of trust involved since it would not do, if the model accidently would have pushed the answers to github.

**Comparison with Phase 1 (no AI) and take-aways**
- Without AI: we were definitely slower, produced fewer, but potentially directly more scoped views, but we understood every line ourselves.
- With AI: we produced much more output in little space of time, but the work transitioned to more supervision and interaction to understand: from writing code to checking it, and asking "where does this come from?" and selecting what can stay and what needs to be left out.
- What has stayed the same since the midpoint reflection of the other group (Part 1):
  - The AI still suggesteed more than was actually needed. There have been some redundant bar plots then, and 13 ideas now (overexploration of the ideas). Choosing what to keep was still our job.
  - Claude still made mistakes in larger code (dashboards) (and could not fix the click bug zero-shot) and still corrected itself once we pointed towards an problem.

