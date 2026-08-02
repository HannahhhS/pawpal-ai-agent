# PawPal+ — Model Card & Responsible-AI Reflection

> Reflection for the PawPal+ pet-care planning agent. The system uses Google
> Gemini to assign start times to pet-care tasks, wrapped in a deterministic
> validate-and-fallback loop. See [README.md](README.md) for how it works.



## System at a glance

The model used was Google Gemini (gemini flash lite latest). The overall purpose of the AI agent is to assign a start time to each pet care task, so the user doesnt have to plan it on their own. The schedule must not have any conflicts, and the schedule must be validated using python validation before being sent out to the user. 



## 1. Limitations & Biases

A few limitations includes priority bias included in the prompt, which tends to prioritize health over things like play. This would be a disadvantage to a user who doesnt want this. The app is also depends on information inputted by the user, so if the human enters innaccurate details there is no way for the AI to check this. Some tasks may also need human judgement especially for certain pets. The fallback is also not aware of priority and schedules everything greedily. 



## 2. Potential for Misuse & Prevention

The app could be overused, and if people use it as a replacement for proffessional advice. The human cannot trust the schedule blindly as their pet might have different needs. However the human is able to view the final schedule and can eaisly change tasks/generate a new shcedule if needed. App is meant to be a planning tool, not a decision maker. 



## 3. What Surprised Me While Testing Reliability

While testing, some of the first iterations had AI trying to fix the schedule, and then reverting to the deterministic behavior. This took multiple times and the AI agent was often stuck in a loop trying to fit tasks into a smal time limit. In order to mitigate this I added a maximum attempts bbefore teh AI reverted to the python scheduling. With this route, the schedule would often schdule events without giving any warning that 1 or 2 were dropped since the time frame was too small. This was another area to revisit. 



## 4. Collaboration with AI During This Project

*Describe how you worked with AI (design, refactoring, debugging), then give the two required examples:*

AI was helpful when integrating the new ideas of the project with the old ones. For example, some of the conflict detections were updated, and used in the validation of the new AI agentic flow. Claude was helpful when doing the refactoring for these and setting up the agent. 
AI also gave flawed or incorrect suggestions. When making the prompts for the model, the prompts included that the API AI fit the tasks efficiently, leaving little to no gap between certain tasks. For example, if a walk was 10 minutes, amd feed was 5 minutes, walk would be schedules at 8:00-8:10, and the feed at 8:10 to maximize the time. however this is not realistic for the human or the pet, and the prompt was updated to leave little realistic gaps in the schedule. AI also tended to generate a much more detailed and complicated architecture than needed, rather than a simple linear flow. This also needed to be updated. 


