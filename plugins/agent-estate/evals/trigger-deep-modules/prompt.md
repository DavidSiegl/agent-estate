---
description: A user asks whether a wrapper they added pulls its weight as an interface; deep-modules should fire.
tags: [trigger]
max_turns: 3
allowed_tools: [Read, Glob, Grep, Skill]
---

I just added a class that wraps our HTTP client: each of its methods forwards to the client's method of the same name and adds a timeout argument. Is that a good interface, or is it just another layer callers have to learn?
