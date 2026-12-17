"""The seven pipeline agents. Five call Claude (extractor, verifier, classifier, summarizer,
trend analyst); the collector and the publisher gate are deterministic code on purpose, so
fetching and the publish decision never depend on model output alone."""
