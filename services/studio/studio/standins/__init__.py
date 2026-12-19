"""Stand-ins for the stages other phases own, behind the contract's signatures (section 4).

``maqam_standin`` stands in for ``packages/maqam`` (Phase 5) and ``visemes_standin`` for
``packages/visemes`` (Phase 4). The Studio uses the real package as soon as it can be imported;
``GET /health`` says which one each stage is using.
"""
