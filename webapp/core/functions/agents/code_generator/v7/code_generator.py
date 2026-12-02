import copy

from core.functions.logging.logger import log_error, log_info

from ..v2.main import CodeGenerator as BaseCodeGenerator

try:
    from ..memory.code_memory import CodeMemory
except Exception:
    CodeMemory = None

try:
    from ..memory.pattern_engine import PatternEngine
except Exception:
    PatternEngine = None

try:
    from ..memory.mistake_engine import MistakeEngine
except Exception:
    MistakeEngine = None

try:
    from ..intelligence.intelligence_fusion import IntelligenceFusion
except Exception:
    IntelligenceFusion = None

try:
    from ..strategy.strategy_executor import StrategyExecutor
except Exception:
    StrategyExecutor = None

try:
    from ..v6.autonomous_controller import AutonomousController
except Exception:
    AutonomousController = None

try:
    from .architecture_evolver import ArchitectureEvolver
except Exception:
    ArchitectureEvolver = None

try:
    from .architecture_mutation_engine import ArchitectureMutationEngine
except Exception:
    ArchitectureMutationEngine = None

try:
    from .evolution_council import EvolutionCouncil
except Exception:
    EvolutionCouncil = None


class CodeGenerator(BaseCodeGenerator):
    """
    CodeGenerator v7 facade.

    The stable v2 generator remains the code-writing engine. v7 adds the
    higher-level attributes built in later stages: memory, intelligence,
    strategy execution, autonomous control, and architecture evolution.
    """

    version = "v7"

    def __init__(self, llm, agent_bus=None, project_root=None):
        super().__init__(llm=llm, agent_bus=agent_bus)

        self.project_root = project_root
        self.attributes = {}

        self.memory = self._build_optional("memory", CodeMemory)
        self.pattern_engine = self._build_optional("pattern_engine", PatternEngine)
        self.mistake_engine = self._build_optional("mistake_engine", MistakeEngine)
        self.intelligence = self._build_intelligence()
        self.strategy_executor = self._build_strategy_executor(project_root)
        self.autonomous_controller = self._build_optional(
            "autonomous_controller",
            AutonomousController,
            self,
        )
        self.architecture_evolver = self._build_optional(
            "architecture_evolver",
            ArchitectureEvolver,
        )
        self.architecture_mutation_engine = self._build_optional(
            "architecture_mutation_engine",
            ArchitectureMutationEngine,
            project_root,
        )
        self.evolution_council = self._build_optional(
            "evolution_council",
            EvolutionCouncil,
        )

        self.capabilities = [
            "generate_code",
            "generate_project",
            "memory_context",
            "intelligence_context",
            "strategy_execution",
            "architecture_analysis",
        ]

    def _build_optional(self, name, cls, *args, **kwargs):
        if cls is None:
            self.attributes[name] = None
            return None

        try:
            obj = cls(*args, **kwargs)
            self.attributes[name] = obj
            return obj
        except Exception as e:
            log_error(f"[CODEGEN_V7] {name} unavailable -> {e}")
            self.attributes[name] = None
            return None

    def _build_intelligence(self):
        if IntelligenceFusion is None:
            self.attributes["intelligence"] = None
            return None

        try:
            obj = IntelligenceFusion()
            self.attributes["intelligence"] = obj
            return obj
        except Exception as e:
            log_error(f"[CODEGEN_V7] intelligence unavailable -> {e}")
            self.attributes["intelligence"] = None
            return None

    def _build_strategy_executor(self, project_root):
        if StrategyExecutor is None:
            self.attributes["strategy_executor"] = None
            return None

        try:
            obj = StrategyExecutor(generator=self, project_root=project_root)
            self.attributes["strategy_executor"] = obj
            return obj
        except Exception as e:
            log_error(f"[CODEGEN_V7] strategy_executor unavailable -> {e}")
            self.attributes["strategy_executor"] = None
            return None

    def _safe_context(self, context):
        if isinstance(context, dict):
            return context

        if isinstance(context, str) and context.strip():
            return {"project_context": context.strip()}

        return {}

    def _extract_features(self, plan, project_context):
        features = []

        if isinstance(plan, dict):
            metadata = plan.get("metadata")
            if isinstance(metadata, dict) and isinstance(metadata.get("features"), list):
                features.extend(metadata["features"])

            if isinstance(plan.get("features"), list):
                features.extend(plan["features"])

        if isinstance(project_context, dict) and isinstance(project_context.get("features"), list):
            features.extend(project_context["features"])

        normalized = []
        seen = set()

        for item in features:
            value = str(item or "").strip()
            key = value.lower()
            if value and key not in seen:
                normalized.append(value)
                seen.add(key)

        return normalized

    def _enrich_context(self, plan, project_context):
        context = dict(self._safe_context(project_context))
        features = self._extract_features(plan, context)

        if features and "features" not in context:
            context["features"] = features

        try:
            if self.memory:
                memory_context = self.memory.build_memory_context(features=features)
                if memory_context:
                    context["code_memory"] = memory_context
        except Exception as e:
            log_error(f"[CODEGEN_V7] memory context failed -> {e}")

        try:
            if self.intelligence and hasattr(self.intelligence, "build_intelligence_context"):
                project_type = None
                if isinstance(plan, dict):
                    project_type = plan.get("project_type") or plan.get("framework")

                intelligence_context = self.intelligence.build_intelligence_context(
                    features=features,
                    project_type=project_type,
                )
                if intelligence_context:
                    context["code_intelligence"] = intelligence_context
        except Exception as e:
            log_error(f"[CODEGEN_V7] intelligence context failed -> {e}")

        return context

    def _record_architecture_signal(self, results):
        if not self.architecture_evolver or not isinstance(results, dict):
            return None

        try:
            result_items = []
            for file_path, code in results.items():
                success = isinstance(code, str) and bool(code.strip())
                result_items.append(
                    {
                        "file": file_path,
                        "success": success,
                        "score": min(len(code or "") // 20, 100) if success else 0,
                    }
                )

            return self.architecture_evolver.analyze({"results": result_items})
        except Exception as e:
            log_error(f"[CODEGEN_V7] architecture signal failed -> {e}")
            return None

    def generate_project(
        self,
        plan,
        project_prompt="",
        project_context=None,
        request_id=None,
        job_id=None,
        project_root=None,
    ):
        try:
            safe_plan = copy.deepcopy(plan) if isinstance(plan, dict) else plan
            root = project_root or self.project_root
            enriched_context = self._enrich_context(safe_plan, project_context)

            log_info(
                f"[CODEGEN_V7] Generating project -> "
                f"{safe_plan.get('project_name') if isinstance(safe_plan, dict) else 'unknown'}",
                request_id=request_id,
                job_id=job_id,
            )

            results = super().generate_project(
                plan=safe_plan,
                project_prompt=project_prompt,
                project_context=enriched_context,
                request_id=request_id,
                job_id=job_id,
                project_root=root,
            )

            self._record_architecture_signal(results)
            return results

        except Exception as e:
            log_error(
                f"[CODEGEN_V7] Project generation failed -> {e}",
                request_id=request_id,
                job_id=job_id,
                exc=e,
            )
            return {}

    def generate_code(
        self,
        file_path,
        project_prompt,
        project_context=None,
        request_id=None,
        job_id=None,
        project_root=None,
        plan=None,
    ):
        enriched_context = self._enrich_context(plan, project_context)

        return super().generate_code(
            file_path=file_path,
            project_prompt=project_prompt,
            project_context=enriched_context,
            request_id=request_id,
            job_id=job_id,
            project_root=project_root or self.project_root,
            plan=plan,
        )

    def get_attributes(self):
        return {
            "version": self.version,
            "capabilities": list(self.capabilities),
            "available": {
                name: value is not None
                for name, value in self.attributes.items()
            },
        }
