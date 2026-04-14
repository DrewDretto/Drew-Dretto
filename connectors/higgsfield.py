"""
connectors/higgsfield.py
Higgsfield prompt generator for RAWZ Jarvis.

This is NOT an API connector — it generates polished, cinematic prompts
ready to paste directly into Higgsfield AI.

The RAWZ style:
  - Hyperspecific lighting (golden hour, neon backlight, practical tungsten, etc.)
  - Named camera angles and lenses (anamorphic, 28mm wide, Dutch tilt, etc.)
  - Color grade descriptors (teal & orange, desaturated earth tones, etc.)
  - Motion language for video (slow push in, parallax drift, handheld urgency, etc.)
  - Cinematic references as shorthand (Michael Mann night, Fincher cold, Wong Kar-wai warmth)
"""


class HiggsfieldConnector:
    """Generates Higgsfield-ready prompts in the RAWZ cinematic style."""

    # No API key needed — this connector is always available
    available = True
    _startup_flags: list[str] = []

    # Style presets that can be referenced by name
    STYLE_PRESETS = {
        "premium": "ultra-high-end commercial, luxury brand aesthetic, aspirational lifestyle",
        "cinematic": "theatrical film quality, anamorphic lens, widescreen 2.39:1 ratio",
        "dark": "noir-influenced, deep shadows, Fincher-cold palette, minimalist negative space",
        "energetic": "dynamic, high contrast, fast-cut energy, bold graphic composition",
        "editorial": "magazine editorial, high fashion, studio-perfect lighting, sharp focus",
        "golden": "golden hour warmth, film grain, nostalgic California vibes, soft bokeh",
        "urban": "gritty cityscape, neon reflections on wet pavement, Michael Mann night",
    }

    # Lighting vocabulary
    LIGHTING = {
        "golden_hour": "soft golden hour backlight, long horizontal shadows, warm 3200K glow",
        "neon": "neon sign spill, cyan and magenta color separation, wet surface reflections",
        "studio": "Profoto beauty dish key light, large softbox fill, white cyc background",
        "dramatic": "single source hard light, deep Rembrandt shadows, 40% fill ratio",
        "natural": "overcast diffused daylight, even skin tones, no visible shadows",
        "tungsten": "warm practical tungsten interior, 2700K, intimate and personal",
        "blue_hour": "civil twilight blue hour, sky gradient from deep indigo to pale cyan",
    }

    # ── Image Prompt ────────────────────────────────────────────────────────

    def generate_image_prompt(
        self,
        client_name: str,
        subject: str,
        style: str = "premium",
        mood: str = "confident and aspirational",
        reference_description: str = "",
        lighting: str = "golden_hour",
        color_grade: str = "teal and orange LUT, slightly desaturated midtones",
        camera: str = "Sony A7R V, 85mm f/1.4, shallow depth of field",
        additional_details: str = "",
    ) -> str:
        """
        Generate a cinematic Higgsfield image prompt.

        Args:
            client_name:          Name of the client (e.g., "Speed Vegas")
            subject:              What's in the shot (e.g., "supercar at race track")
            style:                Style preset key or custom description
            mood:                 Emotional tone / atmosphere
            reference_description: Visual reference to draw from
            lighting:             Lighting key or custom description
            color_grade:          Color grade descriptor
            camera:               Camera and lens specs
            additional_details:   Anything else to include

        Returns:
            A formatted prompt string ready to paste into Higgsfield.
        """
        style_desc = self.STYLE_PRESETS.get(style, style)
        lighting_desc = self.LIGHTING.get(lighting, lighting)

        parts = [
            f"Photorealistic image for {client_name}.",
            f"Subject: {subject}.",
            f"Style: {style_desc}.",
            f"Mood: {mood}.",
            f"Lighting: {lighting_desc}.",
            f"Color grade: {color_grade}.",
            f"Camera: {camera}.",
        ]

        if reference_description:
            parts.append(f"Visual reference: {reference_description}.")

        if additional_details:
            parts.append(additional_details)

        # Close with quality anchors
        parts.append(
            "Rendered at 8K resolution. No lens distortion. No motion blur. "
            "Crisp detail in highlights and shadows. Professional commercial quality."
        )

        prompt = " ".join(parts)
        return self._format_output("IMAGE", client_name, prompt)

    # ── Video Prompt ────────────────────────────────────────────────────────

    def generate_video_prompt(
        self,
        client_name: str,
        scene: str,
        motion: str = "slow push in with subtle parallax",
        duration: str = "6 seconds",
        style: str = "cinematic",
        lighting: str = "golden_hour",
        color_grade: str = "teal and orange LUT, film grain overlay",
        audio_mood: str = "",
        additional_details: str = "",
    ) -> str:
        """
        Generate a cinematic Higgsfield / Kling video prompt.

        Args:
            client_name:     Name of the client
            scene:           Scene description (what's happening)
            motion:          Camera movement description
            duration:        Target clip duration (e.g., "6 seconds", "4 seconds")
            style:           Style preset key or custom description
            lighting:        Lighting key or custom description
            color_grade:     Color grade descriptor
            audio_mood:      Optional: describe the sonic/audio feel
            additional_details: Any extra specifics

        Returns:
            A formatted video prompt string ready to paste into Higgsfield/Kling.
        """
        style_desc = self.STYLE_PRESETS.get(style, style)
        lighting_desc = self.LIGHTING.get(lighting, lighting)

        parts = [
            f"Cinematic {duration} video clip for {client_name}.",
            f"Scene: {scene}.",
            f"Camera motion: {motion}.",
            f"Style: {style_desc}.",
            f"Lighting: {lighting_desc}.",
            f"Color grade: {color_grade}.",
        ]

        if audio_mood:
            parts.append(f"Sonic mood: {audio_mood}.")

        if additional_details:
            parts.append(additional_details)

        # Close with technical specs
        parts.append(
            "Output: 4K 24fps, widescreen 2.39:1 anamorphic crop. "
            "No jump cuts. Smooth, intentional movement. Premium visual quality."
        )

        prompt = " ".join(parts)
        return self._format_output("VIDEO", client_name, prompt)

    # ── Batch Generation ────────────────────────────────────────────────────

    def generate_content_set(
        self,
        client_name: str,
        concept: str,
        count: int = 3,
        style: str = "premium",
    ) -> list[str]:
        """
        Generate a set of variations on a concept — useful for A/B testing
        or creating a cohesive content batch.
        """
        moods = [
            "powerful and confident",
            "aspirational and elevated",
            "intimate and authentic",
            "bold and striking",
            "clean and modern",
        ]
        lightings = list(self.LIGHTING.keys())

        prompts = []
        for i in range(count):
            mood = moods[i % len(moods)]
            lighting = lightings[i % len(lightings)]
            prompt = self.generate_image_prompt(
                client_name=client_name,
                subject=concept,
                style=style,
                mood=mood,
                lighting=lighting,
            )
            prompts.append(prompt)

        return prompts

    # ── Helpers ─────────────────────────────────────────────────────────────

    @staticmethod
    def _format_output(prompt_type: str, client_name: str, prompt: str) -> str:
        """Wrap the raw prompt in a clean, copy-paste-ready block."""
        divider = "─" * 60
        return (
            f"\n{divider}\n"
            f"  RAWZ {prompt_type} PROMPT — {client_name.upper()}\n"
            f"{divider}\n\n"
            f"{prompt}\n\n"
            f"{divider}\n"
        )
