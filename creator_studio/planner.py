"""Offline editorial planning. Templates are drafts, not factual research."""
import re
from urllib.parse import urlsplit
from .engine import validate
from .visual_plan import discovery_queries
from .studio_schematic import studio_enabled
from . import speech_beats
from .direction_profile import validate_profile


# Renderer-independent draft direction. Timing is provisional until narration
# is synthesized; this contract does not claim that a renderer executed it.
def direct_shots(scenes):
    profiles = (
        ("hook", "wide", "slow_push", "high_contrast", "footage", "headline", "impact", "cut"),
        ("explain", "detail", "lateral_track", "soft_directional", "footage", "keyword", "subtle", "match_cut"),
        ("context", "medium", "parallax", "natural", "motion_graphics", "annotation", "ambient", "cut"),
        ("close", "wide", "slow_pull", "soft_directional", "original_3d", "takeaway", "resolve", "fade"),
    )
    shots = []
    start = 0.0
    for index, scene in enumerate(scenes):
        purpose, composition, camera, lighting, provider, typography, audio, transition = profiles[min(index, len(profiles)-1)]
        duration = round(max(2.0, len(scene["narration"].split()) / 2.5 + 0.4), 2)
        shots.append(dict(scene_index=index, purpose=purpose, composition=composition,
                          camera=camera, lighting=lighting, preferred_provider=provider,
                          typography=typography, audio_cue=audio, transition=transition,
                          query=scene.get("query", ""), narration=scene["narration"],
                          source_url=scene.get("source_url"), start_seconds=round(start, 2),
                          duration_seconds=duration))
        start += duration
    return {"schema_version": 1, "timing": "estimated_pending_narration",
            "style": {"palette": "coherent_neutral", "caption_safe_area": 0.12},
            "duration_seconds": round(start, 2), "shots": shots,
            "execution_status": "draft_not_rendered"}

def plan_story(topic: str, facts: list[str] | None = None, source_urls: list[str] | None = None) -> dict:
    topic = " ".join(topic.split())
    if not 1 <= len(topic) <= 80:
        raise ValueError("Topic must contain 1–80 characters")
    facts = facts or []
    if len(facts)>2 or any(not 1<=len(x.split())<=16 or len(x)>180 for x in facts):
        raise ValueError("Supply up to two reviewed facts of 16 words each")
    source_urls = source_urls or []
    if source_urls and len(source_urls) != len(facts):
        raise ValueError("Supply one source URL per fact, or omit all URLs")
    for url in source_urls:
        if len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError("Invalid source URL")
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError("Source URLs must be HTTP(S) without credentials")
    provenance = [{"scene_index": i + 1, "claim": fact, "source_url": source_urls[i] if source_urls else None,
                   "verification": "unverified"} for i, fact in enumerate(facts)]
    hook = "What should you know about " + topic.rstrip("?.!") + "?"
    # Keep the topic in the headline when a phrase is too long for narration.
    if len(hook.split())>18:
        hook = "What makes this subject worth exploring?"
    items = [
        {"heading":topic,"narration":hook,"visual":"orbit"},
        {"heading":"What we know","narration":facts[0] if facts else "First, separate what already exists from what is still a possibility.","visual":"chip"},
        {"heading":"Context","narration":facts[1] if len(facts)>1 else "Look at the evidence and consider what remains uncertain.","visual":"network"},
        {"heading":"Takeaway","narration":"What would you like to understand next?","visual":"horizon"},
    ]
    # Long user facts and a long topic must never bypass compact limits.
    if sum(len(s["narration"].split()) for s in items)>70:
        items[0]["narration"]="What makes this subject worth exploring?"
    # Keep stock opt-in unchanged; queries are useful when the operator enables it.
    subject = " ".join(re.findall(r"[a-zA-Z0-9]+", topic)[:8])
    # Each reviewed fact is attached to its actual narration scene. Shot cues
    # remain topic-independent; supplied evidence can narrow the search.
    shot_terms = ("", "detail", "context", "overview")
    for index, (item, shot) in enumerate(zip(items, shot_terms)):
        query = (subject + " " + shot).strip()
        if 1 <= index <= len(facts):
            alternatives = discovery_queries(subject, item["narration"])
            if len(alternatives) > 1:
                query = alternatives[-1]
            if source_urls:
                item["source_url"] = source_urls[index - 1]
        item["query"] = query[:120]
    spec=validate({"title":topic,"scenes":items})
    return {"project":spec,"direction":direct_shots(items),"metadata":{"title":topic,
        "description":"A short exploration of "+topic+". Review all factual claims before publishing.",
        "keywords":list(dict.fromkeys(re.findall(r"[a-zA-Z0-9]+",topic.lower())))[:8],
        "provenance":provenance,"review_required":True,"research_verified":False,
        "method":"offline template; supplied facts are not independently verified"}}


def explicit_three_stage_labels(text):
    """Preserve an explicitly enumerated three-beat clause sequence.

    Conservative: require First, a punctuation-delimited Then/Next and
    Finally. Do not infer extra stages from incidental chronology words.
    Every label is still a bounded contiguous phrase from the narration.
    """
    from .motion_design import validate_graphic, _words
    if re.search(r"\b(versus|whereas|compared (?:with|to)|rather than|in contrast)\b", text, re.I):
        return None
    match = re.fullmatch(
        r"(first\b[^;,.!?]+)[,;]\s*(?:and\s+)?((?:then|next)\b[^;,.!?]+)[,;]\s*(?:and\s+)?(finally\b[^;,.!?]+)[.!?]?",
        text.strip(), flags=re.I)
    if not match:
        return None
    labels=[]
    for clause in match.groups():
        if len(_words(clause)) < 3:
            return None
        phrase=clause.split()[:5]
        label=" ".join(phrase)
        while len(label)>40 or len(_words(label))>5:
            phrase=phrase[:-1]
            label=" ".join(phrase)
        if len(_words(label))<3:
            return None
        labels.append(label)
    try:
        return validate_graphic({"layout":"sequence","labels":labels},text)["labels"]
    except ValueError:
        return None



def seed_germination_direction(labels):
    """Only explicit seed hydration, root growth and shoot growth, in order."""
    if len(labels) != 3:
        return False
    # A narrow positive-language recipe, not a botanical classifier.
    if any(re.search(r"\b(?:not|never|no|without|fails?|cannot|rather)\b", label, re.I)
           for label in labels):
        return False
    patterns = (
        r"^first\s+(?:(?:a|the)\s+)?seeds?\s+(?:swells?\b|(?:absorbs?|soaks?)\s+(?:up\s+)?water\b)",
        r"^(?:then|next)\s+(?:(?:a|the)\s+)?roots?\s+(?:grows?|emerges?|extends?|appears?)\b",
        r"^finally\s+(?:(?:a|the)\s+)?shoots?\s+(?:grows?|emerges?|rises?|appears?|sprouts?)\b",
    )
    return all(re.search(pattern, label, re.I) for label, pattern in zip(labels, patterns))


def assembly_direction(labels):
    """Admit only an explicit base / alignment / closure sequence."""
    if len(labels)!=3:
        return False
    patterns=(
        r"^first\s+(?:(?:a|the)\s+)?base\s+(?:rests?|stands?|waits?|sits?)\b",
        r"^(?:then|next)\s+(?:(?:the|two)\s+)?(?:parts|modules|components)\s+align\b",
        r"^finally\s+(?:(?:a|the)\s+)?(?:cover|frame|lid)\s+closes?\b",
    )
    return all(re.search(pattern,label,re.I) for label,pattern in zip(labels,patterns))


# Recognize only a small, generic grammar of observable motion. This is
# a conservative offline heuristic, not parsing arbitrary English or
# verifying that a narrated claim is factual.
_MOTION_VERBS = re.compile(
    r"^(?:moves?|rotates?|spins?|turns?|rolls?|slides?|flows?|rises?|falls?|"
    r"descends?|climbs?|crosses|cross|travels?|passes|pass|opens?|closes?|"
    r"lifts?|drops?|enters?|exits?|arrives?|departs?|lands?|swings?|"
    r"expands?|contracts?|bends?|shifts?|drifts?|floats?|sinks?|"
    r"fractures?|breaks?|splits?|merges?|collides?|aligns?|pours?)$", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:not|no|never|without|cannot|can't|could|would|should|may|might|"
    r"must|will|if|imagine|perhaps|maybe|suppose|whether|unless|"
    r"hypothetically|fails?|failed|almost|doesn't|don't|isn't|aren't)\b", re.I)
_ARTICLES = {"a", "an", "the"}
_ABSTRACT_START = {"i", "we", "you", "he", "she", "it", "they", "this", "that",
                   "these", "those", "there", "what", "which", "who", "how",
                   "why", "some", "any", "every", "each", "one", "someone",
                   "something", "nothing", "everything", "first", "then", "next",
                   "finally", "when", "while", "after", "before", "and", "but",
                   "is", "are", "was", "were", "be", "been", "being", "do", "does",
                   "did", "has", "have", "had"}
_LOCATIVE = {"in", "inside", "on", "over", "under", "through", "across",
             "along", "into", "onto", "down", "up", "near", "around", "toward",
             "towards", "between", "from", "at"}


def explicit_shot_intent(narration):
    """Extract a bounded subject/action/location from a simple positive sentence.

    Preserve only contiguous spoken terms; no inferred actors, synonyms,
    generated search syntax or factual claims. Complex, negative and modal
    clauses deliberately fall back to the existing planner.
    """
    if _UNCERTAIN.search(narration) or "?" in narration:
        return None
    clause = narration.strip().rstrip(".!")
    if re.search(r"[,;:!?]|\b(?:and|or|but|as|because|while|which|that|although)\b", clause, re.I):
        return None
    if not re.fullmatch(r"[A-Za-z0-9 -]+", clause):
        return None
    tokens = clause.split()
    if tokens and tokens[0].casefold() in _ARTICLES:
        tokens = tokens[1:]
    if not tokens or tokens[0].casefold() in _ABSTRACT_START:
        return None
    verb_indexes = [i for i, word in enumerate(tokens) if _MOTION_VERBS.fullmatch(word)]
    if len(verb_indexes) != 1:
        return None
    verb = verb_indexes[0]
    if not 1 <= verb <= 4:
        return None
    subject_words = tokens[:verb]
    if any(w.casefold() in _ABSTRACT_START | _ARTICLES | _LOCATIVE for w in subject_words):
        return None
    subject = " ".join(subject_words)
    tail = tokens[verb+1:]
    # A spoken location follows a preposition; preserve it as one phrase.
    location = next((i for i, word in enumerate(tail) if word.casefold() in _LOCATIVE), None)
    if location is None:
        action = " ".join(tokens[verb:])
        setting = "context"
    else:
        action = " ".join([tokens[verb], *tail[:location]])
        setting = " ".join(tail[location:])
        if location == len(tail)-1:
            return None
    if not (len(subject) <= 60 and len(action) <= 35 and len(setting) <= 23):
        return None
    return subject, action, setting



def explicit_rotation_model(narration):
    """Narrow positive, in-place rotation recipes; not a geometry inference model."""
    if _UNCERTAIN.search(narration) or "?" in narration:
        return None
    text = narration.strip().rstrip(".!").casefold()
    # All variants describe an explicit actor and observable rotation.
    # Exclude rolling travel, figurative turning, and unsupported objects.
    variants = (
        (r"(?:a |the )?spoked wheel (?:rotates|spins|turns)(?: in place| around (?:its|the) axis)?", "spoked_wheel"),
        (r"(?:the )?wind turbine blades (?:rotate|spin|turn)(?: offshore| around (?:their|the) axis)?", "turbine_rotor"),
        (r"(?:the )?two gears (?:rotate|spin|turn)(?: together| in place)?", "gear_pair"),
    )
    return next((model for pattern, model in variants if re.fullmatch(pattern, text)), None)



def explicit_hinge_direction(narration):
    """Recognize an explicitly hinged door or lid and its direction only."""
    if _UNCERTAIN.search(narration) or "?" in narration:
        return None
    match = re.fullmatch(
        r"(?:a |the )?hinged (door|lid) (opens|closes)(?: slowly| gently)?",
        narration.strip().rstrip(".!").casefold())
    if not match:
        return None
    actor, verb = match.groups()
    direction = "open" if verb == "opens" else "close"
    return "hinge_" + direction, actor + "_" + direction



def explicit_multi_actor_model(narration):
    """Recognize only complete three-beat, positive, ordered choreography."""
    if _UNCERTAIN.search(narration) or "?" in narration:
        return None
    text=narration.strip().rstrip(".!").casefold()
    variants=(
        (r"first (?:the |a )?hinged lid opens[,;] (?:then|next) (?:the |a )?tray rises[,;] finally (?:the )?tray lowers", "lid_tray"),
        (r"first (?:the |a )?hinged gate opens[,;] (?:then|next) (?:the |a )?cart passes[,;] finally (?:the )?gate closes", "gate_cart"),
    )
    return next((model for pattern,model in variants if re.fullmatch(pattern,text)),None)


def plan_script(title: str, script: str, *, stock=False, tts="espeak",
                voice="bm_george", format="vertical", direction_profile=None, production_profile=None) -> dict:
    """Convert a user-authored English script into the existing adaptive contract.

    This is deterministic, not factual research or a language model. All
    narration and graphic labels come from the supplied script.
    """
    from .motion_design import validate_graphic, _words
    from .storycraft import caption_blocks

    if not isinstance(title, str) or not isinstance(script, str):
        raise ValueError("Title and script must be text")
    title = " ".join(title.split())
    script = " ".join(script.split())
    if not 1 <= len(title) <= 160 or not 1 <= len(script) <= 9000:
        raise ValueError("Title/script outside supported length")
    if type(stock) is not bool:
        raise ValueError("stock must be boolean")

    from .production_profile import expand
    settings=expand({"production_profile":production_profile,"direction_profile":direction_profile})
    direction_profile = validate_profile(settings.get("direction_profile"))
    measured_profile = speech_beats.enabled({"media_strategy": "adaptive"}, direction_profile)

    def labels_for(text):
        words = text.split()
        # Prefer an actual clause boundary; fallback to bounded contiguous
        # spoken phrases, never invent information or omit narration.
        options = []
        three = explicit_three_stage_labels(text)
        if three:
            options.append(three)
        # Prefer labels that start at actual authored beat boundaries, not
        # arbitrary tail words. Fall back if the first occurrence is ambiguous.
        beats = speech_beats.plan_beats(text, direction_profile) if measured_profile else []
        if len(beats) == 2:
            labels = []
            cursor = 0
            spoken = _words(text)
            for beat in beats:
                tokens = beat.split()[:5]
                while tokens and len(" ".join(tokens)) > 40:
                    tokens.pop()
                label = " ".join(tokens)
                words_in_label = _words(label)
                if not words_in_label:
                    break
                first_hit = next((i for i in range(len(spoken))
                                  if spoken[i:i+len(words_in_label)] == words_in_label), None)
                if first_hit != cursor:
                    break
                labels.append(label)
                cursor += len(_words(beat))
            if len(labels) == 2:
                options.append(labels)
        blocks = caption_blocks(text, max_words=5, max_chars=40)
        comparison = re.split(r"\b(?:versus|whereas|compared (?:with|to)|rather than|in contrast)\b", text, maxsplit=1, flags=re.I)
        if len(comparison) == 2 and all(part.strip() for part in comparison):
            options.append([" ".join(comparison[0].split()[-5:]), " ".join(comparison[1].split()[:5])])
        if 2 <= len(words) <= 10:
            middle = (len(words)+1)//2
            options.append([" ".join(words[:middle]), " ".join(words[middle:])])
        if len(blocks) >= 2:
            options.append([" ".join(blocks[0]), " ".join(blocks[-1])])
        for n in range(min(5, len(words)//2), 0, -1):
            options.append([" ".join(words[:n]), " ".join(words[-n:])])
        for labels in options:
            try:
                return validate_graphic({"layout":"sequence","labels":labels}, text)["labels"]
            except ValueError:
                continue
        raise ValueError("A scene needs two distinct spoken phrases; expand the script")

    # Sentence boundaries preserve the supplied words. Long sentences are
    # subdivided at word boundaries without changing the actual utterance.
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+", script):
        if any(len(word) > 120 for word in sentence.split()):
            raise ValueError("Script contains an excessively long token")
        # A complete punctuated visual beat pair is one clip even if the
        # old 16-word cut would split it mid-clause. Bound planned clips
        # to the existing 240-character budget and 30 spoken words.
        if (measured_profile and len(sentence) <= 240 and len(sentence.split()) <= 30
                and len(speech_beats.plan_beats(sentence, direction_profile)) == 2):
            chunks.append(sentence)
            continue
        pending = []
        for word in sentence.split():
            if pending and (len(pending) >= 16 or len(" ".join(pending + [word])) > 240):
                chunks.append(" ".join(pending))
                pending = []
            pending.append(word)
        if pending:
            chunks.append(" ".join(pending))
    # Attach short fragments to the next/previous beat where possible.
    merged = []
    for chunk in chunks:
        if merged and (len(chunk.split()) < 3 or len(merged[-1].split()) < 3):
            joined = merged[-1] + " " + chunk
            if len(joined) <= 350 and len(joined.split()) <= 42:
                merged[-1] = joined
                continue
        merged.append(chunk)
    if not 1 <= len(merged) <= 30:
        raise ValueError("Script exceeds the 30-scene limit")
    default_subject = title[:60].strip()
    scenes = []
    for index, text in enumerate(merged, 1):
        labels = labels_for(text)
        if re.search(r"\b(versus|whereas|compared (?:with|to)|rather than|in contrast)\b", text, re.I):
            goal, layout = "compare", "comparison"
        elif re.search(r"\b(first|then|next|finally|after|before|step|process)\b", text, re.I):
            goal, layout = "explain_process", "sequence"
        else:
            goal, layout = "show_action", "sequence"
        subject, action, setting = default_subject, labels[0][:35].strip(), "context"
        if stock and goal == "show_action":
            intent = explicit_shot_intent(text)
            if intent is not None:
                subject, action, setting = intent
        graphic = {"layout":layout,"labels":labels}
        # Explicit narrated chronology permits an abstract progression.
        # Do not infer physical rotation/separation from arbitrary words.
        words = _words(text)
        offsets = [next(i for i in range(len(words)) if words[i:i+len(_words(label))] == _words(label))
                   for label in labels]
        if goal == "explain_process" and any(word in ("then","next","finally","afterward","afterwards")
                                               for word in words[offsets[0]+1:offsets[-1]+1]):
            graphic["motion"]="stage_progression"
            if studio_enabled(direction_profile):
                graphic["render_style"]="studio_3d"
                graphic["studio_look"]="cinematic"
                graphic["studio_annotation"]="captions_only"
                # Only explicit transfer wording admits the channel metaphor.
                # Chronology alone is not evidence of physical transport.
                if len(labels)==3 and (multi_actor := explicit_multi_actor_model(text)):
                    graphic["studio_model"]=multi_actor
                    graphic["studio_camera"]="fixed"
                elif seed_germination_direction(labels) and not re.search(r"\b(?:not|never|no|without|fails?|cannot)\b",text,re.I):
                    graphic["studio_model"]="seed_germination"
                    graphic["studio_camera"]="fixed"
                elif assembly_direction(labels) and not re.search(r"\b(?:not|never|no|without|fails?|cannot)\b",text,re.I):
                    graphic["studio_model"]="component_assembly"
                    graphic["studio_camera"]="story_reveal"
                elif (re.search(r"\b(?:packets?|signals?|messages?|data)\b",text,re.I)
                        and re.search(r"\b(?:relays?|routers?|networks?|nodes?)\b",text,re.I)
                        and re.search(r"\b(?:moves?|flows?|travels?|passes?|routes?|forwards?|transmits?)\b",text,re.I)):
                    graphic["studio_model"]="network_relay"
                    graphic["studio_camera"]="story_reveal"
                elif re.search(r"\b(?:flows?|moves?|travels?|passes?) through\b",text,re.I):
                    graphic["studio_model"]="transport_channel"
                    graphic["studio_camera"]="story_reveal"
        if goal == "show_action" and len(labels) == 2 and (model := explicit_rotation_model(text)):
            # Keep an honest abstract 2D rotation when Blender is disabled.
            # Native capability adds the specific geometry, never stock credit.
            graphic["motion"] = "rotation"
            if studio_enabled(direction_profile):
                graphic.update(render_style="studio_3d", studio_model=model,
                               studio_camera="fixed", studio_look="cinematic",
                               studio_annotation="captions_only")
        if goal == "show_action" and len(labels) == 2 and (hinge := explicit_hinge_direction(text)):
            motion, model = hinge
            graphic["motion"] = motion
            if studio_enabled(direction_profile):
                graphic.update(render_style="studio_3d", studio_model=model,
                               studio_camera="fixed", studio_look="cinematic",
                               studio_annotation="captions_only")
        scenes.append({"scene_id":f"scene-{index:02}", "narration":text,
                       "subject":subject, "action":action, "setting":setting,
                       "heading":labels[0], "media_strategy":"adaptive",
                       "visual_goal":goal, "graphic":graphic})
    return validate({"schema_version":1,"title":title,"scenes":scenes,
                     "stock":stock,"tts":tts,"voice":voice,"format":format,
                     **({"direction_profile":direction_profile} if direction_profile else {}),
                     **({"production_profile":production_profile} if production_profile else {})})
