from core.functions.logging.logger import log_info, log_error

from .stages.v1 import DebuggerAgent as V1Debugger
from .stages.v2 import SemanticChecker, FeatureValidator, DependencyChecker
from .stages.v3 import FixGenerator, PatchEngine, ConfidenceScorer
from .stages.v4.runtime_executor import RuntimeExecutor
from .stages.v5.error_normalizer import ErrorNormalizer
from .memory import MistakeStore, PatternLearning
from .integration import CodegenBridge, PlannerFeedback
from .stages.v6.root_cause_engine import RootCauseEngine
from .stages.v7.ast_patcher import ASTPatcher
from .stages.v7.diff_engine import DiffEngine
from .stages.v8.test_runner import TestRunner
from .stages.v8.test_analyzer import TestAnalyzer
from .stages.v9.regression_guard import RegressionGuard
from .stages.v10.learning_engine import LearningEngine
# -------- Stage 11+ Imports --------
from .stages.v11.self_healing_loop import SelfHealingLoop
# -------- Stage 12 --------
from .stages.v12.diff_scorer import DiffScorer
from .stages.v12.change_classifier import ChangeClassifier
from .stages.v12.impact_analyzer import ImpactAnalyzer
# -------- Stage 13 --------
from .stages.v13.patch_ranker import PatchRanker
from .stages.v13.fix_clusterer import FixClusterer
# -------- Stage 14 --------
from .stages.v14.strategy_selector import StrategySelector
from .stages.v14.failure_pattern_miner import FailurePatternMiner
# -------- Stage 15 --------
from .stages.v15.loop_controller import LoopController
from .stages.v15.stability_detector import StabilityDetector
from .stages.v16.fix_validator import FixValidator
from .stages.v17.contextual_fix_engine import ContextualFixEngine
from .stages.v18.fix_simulator import FixSimulator
from .stages.v19.failure_intelligence import FailureIntelligence
from .stages.v20.self_evolution import SelfEvolution
from .stages.v21.task_scheduler import TaskScheduler
# -------- Stage 22 --------
from .stages.v22.error_embedding_index import ErrorEmbeddingIndex
from .stages.v22.pattern_graph import PatternGraph
from .stages.v22.fix_success_tracker import FixSuccessTracker
# -------- Stage 23 --------
from .stages.v23.exploration_controller import ExplorationController
from .stages.v23.strategy_memory import StrategyMemory
from .stages.v23.fix_policy_engine import FixPolicyEngine
from .stages.v23.predictive_engine import PredictiveEngine
from .stages.v23.risk_analyzer import RiskAnalyzer
# -------- Stage 24 --------
from .stages.v24.task_decomposer import TaskDecomposer
from .stages.v24.planning_engine import PlanningEngine
from .stages.v24.agent_selector import AgentSelector
from .stages.v24.adaptive_agent_router import AdaptiveAgentRouter
from .stages.v24.multi_agent_coordinator import MultiAgentCoordinator
from .stages.v24.execution_graph import ExecutionGraph
from .stages.v24.self_planner import SelfPlanner
from .stages.v24.coordination_memory import CoordinationMemory
from .stages.v24.code_optimizer import CodeOptimizer
from .stages.v24.refactor_engine import RefactorEngine
from .stages.v24.tech_debt_detector import TechDebtDetector
# -------- Stage 25 --------
from .stages.v25.system_monitor import SystemMonitor
from .stages.v25.task_generator import TaskGenerator
from .stages.v25.self_improver import SelfImprover
from .stages.v25.evolution_engine import EvolutionEngine
from .stages.v25.pipeline_tuner import PipelineTuner
from .stages.v25.strategy_evolver import StrategyEvolver
from .stages.v25.debugger_optimizer import DebuggerOptimizer
from .stages.v25.autonomous_loop import AutonomousLoop


class DebuggerAgent:

    def __init__(self, llm=None):
        self.llm = llm

        self.v1 = V1Debugger(llm)
        self.semantic = SemanticChecker()
        self.feature_validator = FeatureValidator()
        self.dependency_checker = DependencyChecker()
        self.fixer = FixGenerator()
        self.patcher = PatchEngine()
        self.confidence = ConfidenceScorer()
        self.memory = MistakeStore()
        self.patterns = PatternLearning(self.memory)
        self.codegen_bridge = CodegenBridge()
        self.planner_feedback = PlannerFeedback()
        self.runtime = RuntimeExecutor()
        self.normalizer = ErrorNormalizer()
        self.root_cause = RootCauseEngine()
        self.ast_patcher = ASTPatcher()
        self.test_runner = TestRunner()
        self.test_analyzer = TestAnalyzer()
        self.regression_guard = RegressionGuard()
        self.learning = LearningEngine(self.memory, self.patterns)
        # -------- Stage 11+ --------
        self.self_heal = SelfHealingLoop(
            debugger=self,
            test_runner=self.test_runner,
            test_analyzer=self.test_analyzer,
            regression_guard=self.regression_guard,
            max_iterations=3
        )
        # -------- Stage 12 --------
        self.diff_scorer = DiffScorer()
        self.change_classifier = ChangeClassifier()
        self.impact_analyzer = ImpactAnalyzer()
        # -------- Stage 13 --------
        self.patch_ranker = PatchRanker()
        self.fix_clusterer = FixClusterer()
        # -------- Stage 14 --------
        self.strategy_selector = StrategySelector()
        self.failure_miner = FailurePatternMiner()
        # -------- Stage 15 --------
        self.loop_controller = LoopController()
        self.stability_detector = StabilityDetector()
        self.fix_validator = FixValidator()
        self.context_engine = ContextualFixEngine()
        self.simulator = FixSimulator()
        self.failure_intel = FailureIntelligence()
        self.self_evolution = SelfEvolution(self.memory)
        self.diff_engine = DiffEngine()
        # -------- Stage 21 --------
        self.scheduler = TaskScheduler(
            handler=self._scheduler_handler,
            max_workers=3,
            queue_size=100,
            retry_limit=2
        )
        self.scheduler.start()
        # -------- Stage 22 --------
        self.error_index = ErrorEmbeddingIndex()
        self.pattern_graph = PatternGraph()
        self.fix_tracker = FixSuccessTracker()
        # -------- Stage 23 --------
        self.strategy_memory = StrategyMemory()
        self.policy_engine = FixPolicyEngine(self.strategy_memory)
        self.predictive_engine = PredictiveEngine(self.pattern_graph, self.fix_tracker)
        self.risk_analyzer = RiskAnalyzer(self.fix_tracker)
        self.explorer = ExplorationController()
        # -------- Stage 24 --------
        self.coordination_memory = CoordinationMemory()

        self.agent_router = AdaptiveAgentRouter(
            success_tracker=self.fix_tracker,
            strategy_memory=self.strategy_memory
        )

        self.agent_selector = AgentSelector(router=self.agent_router)

        self.multi_agent = MultiAgentCoordinator(
            coordination_memory=self.coordination_memory
        )

        self.execution_graph = ExecutionGraph()
        self.task_decomposer = TaskDecomposer()
        self.planner_engine = PlanningEngine()

        self.self_planner = SelfPlanner(
            decomposer=self.task_decomposer,
            planner=self.planner_engine,
            selector=self.agent_selector,
            coordinator=self.multi_agent,
            execution_graph=self.execution_graph
        )

        self.optimizer = CodeOptimizer()
        self.refactor_engine = RefactorEngine()
        self.tech_debt = TechDebtDetector()
        # -------- Stage 24 Agent Registration --------
        self.multi_agent.register("syntax", self._agent_syntax)
        self.multi_agent.register("semantic", self._agent_semantic)
        self.multi_agent.register("runtime", self._agent_runtime)
        self.multi_agent.register("dependency", self._agent_dependency)
        self.multi_agent.register("test", self._agent_test)
        # -------- Stage 25 --------
        self.system_monitor = SystemMonitor()
        self.task_generator = TaskGenerator()
        self.self_improver = SelfImprover(self.memory)
        self.evolution_engine = EvolutionEngine(self.memory)
        self.pipeline_tuner = PipelineTuner()
        self.strategy_evolver = StrategyEvolver(self.strategy_memory)
        self.debugger_optimizer = DebuggerOptimizer()

        self.autonomous_loop = AutonomousLoop(
            monitor=self.system_monitor,
            task_generator=self.task_generator,
            improver=self.self_improver,
            evolution_engine=self.evolution_engine,
            tuner=self.pipeline_tuner,
            strategy_evolver=self.strategy_evolver,
            optimizer=self.debugger_optimizer
        )


    def debug(self, project_path, errors, project_context="", request_id=None):
        """Expose the legacy diagnosis contract used by project_service."""
        debugger = getattr(self, "v1", None)
        debug_method = getattr(debugger, "debug", None)
        if not callable(debug_method):
            raise RuntimeError("Legacy debugger debug() method is unavailable")

        return debug_method(
            project_path,
            errors,
            project_context=project_context,
            request_id=request_id,
        )


    def _single_pass(self, project_path, files=None, features=None, request_id=None):

        try:
            log_info("[DEBUGGER] Starting analysis", request_id=request_id)

            # ---------------- Stage 1 ----------------
            static_errors = self.v1.analyze_project(
                project_path,
                files or [],
                request_id=request_id
            )

            project_files = self._load_project_files(project_path, files, request_id)
            
            # -------- Stage 24: Multi-Agent Planning --------
            planner_errors = []
            planner_fixes = []

            try:
                planner_result = self.self_planner.execute(
                    project_files,
                    context_builder=lambda task: {
                        "project_path": project_path,
                        "project_files": project_files
                    }
                )

                if isinstance(planner_result, dict):
                    planner_errors = planner_result.get("errors") or []
                    planner_fixes = planner_result.get("fixes") or []

                    if not isinstance(planner_errors, list):
                        planner_errors = []

                    if not isinstance(planner_fixes, list):
                        planner_fixes = []

            except Exception as e:
                log_error(f"[STAGE24] Planner execution failed → {e}", request_id=request_id)
                        
            runtime_errors = []

            try:
                entry_file = None

                # simple heuristic: first file or main.py/app.py
                if isinstance(files, list) and files:
                    for f in files:
                        name = f.get("file")
                        if name in ("main.py", "app.py"):
                            entry_file = name
                            break

                    if not entry_file and files:
                        first = files[0]
                        if isinstance(first, dict):
                            entry_file = first.get("file")

                if entry_file:
                    runtime_result = self.runtime.execute(
                        project_path,
                        entry_file,
                        request_id=request_id
                    )

                    if runtime_result and isinstance(runtime_result, dict) and runtime_result.get("message"):
                        runtime_errors.append(runtime_result)

            except Exception as e:
                log_error(f"[DEBUGGER] Runtime execution failed → {e}", request_id=request_id)

            # ---------------- Stage 2 ----------------
            semantic_errors = []
            for item in project_files:
                semantic_errors.extend(
                    self.semantic.check(
                        item.get("file"),
                        item.get("code"),
                        request_id=request_id
                    )
                )

            feature_errors = self.feature_validator.check(
                project_files,
                features=features,
                request_id=request_id
            )

            dependency_errors = self.dependency_checker.check(
                project_files,
                request_id=request_id
            )

            # 🔥 Merge + deduplicate
            all_errors = self._deduplicate(
                static_errors
                + semantic_errors
                + feature_errors
                + dependency_errors
                + runtime_errors
                + planner_errors
            )
            
            print("DEBUG ERRORS:", len(all_errors))
            
            try:
                normalized_errors = self.normalizer.normalize_batch(all_errors) or []
            except Exception as e:
                log_error(f"[DEBUGGER] Normalization failed → {e}", request_id=request_id)
                normalized_errors = []
                
            # -------- Stage 22: Error Indexing --------
            try:
                for err in normalized_errors:
                    self.error_index.add(err)
            except Exception as e:
                log_error(f"[STAGE22] Error indexing failed → {e}", request_id=request_id)

            
            root_causes = []

            try:
                root_causes = self.root_cause.analyze(all_errors, normalized_errors)
            except Exception as e:
                log_error(f"[DEBUGGER] Root cause failed → {e}", request_id=request_id)
            
            # -------- Stage 22: Pattern Graph --------
            try:
                self.pattern_graph.build(all_errors, root_causes)
            except Exception as e:
                log_error(f"[STAGE22] Pattern graph failed → {e}", request_id=request_id)
                
    
            # attach root cause into errors (non-breaking)
            for err in all_errors:
                err_msg = str(err.get("message")).lower()

                for rc in root_causes:
                    rc_msg = str(rc.get("root_cause")).lower()

                    if rc_msg and rc_msg in err_msg:
                        err["root_cause"] = rc.get("root_cause")
                        break
            
            # -------- Stage 24: Tech Debt Detection --------
            try:
                debt_issues = self.tech_debt.detect(project_files)
                if isinstance(debt_issues, list):
                    all_errors.extend(debt_issues)
            except Exception as e:
                log_error(f"[STAGE24] Tech debt detection failed → {e}", request_id=request_id)
                            
            # ---------------- Stage 3 ----------------
            fixes = self.fixer.generate(all_errors) or []

            if not isinstance(fixes, list):
                fixes = []

            if isinstance(planner_fixes, list):
                fixes.extend(planner_fixes)

            # inject root-cause awareness (non-breaking)
            for fix in fixes:
                for err in all_errors:
                    if err.get("file") == fix.get("file") and err.get("root_cause"):
                        fix["root_cause"] = err.get("root_cause")
                        break
                    
            fixes = self.confidence.score(fixes, all_errors) or []

            if not isinstance(fixes, list):
                fixes = []
            fixes = self.context_engine.enhance(fixes, project_files) or []

            if not isinstance(fixes, list):
                fixes = []
            fixes = self.failure_intel.analyze(fixes, self.memory) or []

            if not isinstance(fixes, list):
                fixes = []
                
            fixes = self.simulator.simulate(fixes) or []

            if not isinstance(fixes, list):
                fixes = []

            # 🔒 sanitize before combinations
            fixes = [f for f in fixes if isinstance(f, dict)]

            fixes = self.simulator.simulate_combinations(fixes) or []

            if not isinstance(fixes, list):
                fixes = []
            
            
            normalized_fixes = []
            for f in fixes:
                if not isinstance(f, dict):
                    continue
                f.setdefault("action", "modify")
                f.setdefault("type", "simulated_fix")
                normalized_fixes.append(f)

            fixes = normalized_fixes
            # ==============================
            # 🚀 Stage 12–15 Intelligence Pipeline
            # ==============================

            
            try:
                enhanced_fixes = []

                for fix in fixes:
                    try:
                        file_path = fix.get("file")
                        if not file_path:
                            continue

                        from .stages.v1.file_handler import resolve_path, read_file

                        full_path = resolve_path(project_path, file_path)
                        if not full_path:
                            continue

                        original_code = read_file(full_path, file_path, request_id)
                        if original_code is None:
                            continue
                        
                        if not fix.get("fix"):
                            continue
                        
                        # simulate simple change (safe)
                        simulated_code = original_code + f"\n# PATCH_SIMULATION\n{fix.get('fix')}\n"

                        validation = self.fix_validator.validate(original_code, simulated_code)
                        if not self.fix_validator.is_valid(validation):
                            continue                    

                        diff = self.diff_engine.generate_diff(
                            original_code,
                            simulated_code,
                            file_path=file_path
                        )

                        diff = diff if isinstance(diff, dict) else {}
                        diff_score = self.diff_scorer.score(diff)

                        changes = diff.get("changes", []) if isinstance(diff, dict) else []
                        classified = self.change_classifier.classify(changes)

                        # summary = diff_score.get("summary", {}) if isinstance(diff_score, dict) else {}
                        summary = diff.get("summary") if isinstance(diff, dict) else {}
                        if not isinstance(summary, dict):
                            summary = {}

                        impact = self.impact_analyzer.analyze(classified, summary)

                        fix["diff_score"] = diff_score
                        fix["impact"] = impact

                        enhanced_fixes.append(fix)

                    except Exception:
                        continue

                # -------- Cluster --------
                clusters = self.fix_clusterer.cluster(enhanced_fixes) or []

                clustered_fixes = [
                    c.get("representative")
                    for c in clusters
                    if isinstance(c, dict) and c.get("representative")
                ]

                if not clustered_fixes:
                    clustered_fixes = enhanced_fixes  # fallback

                # -------- Rank --------
                if clustered_fixes:
                    fixes = self.patch_ranker.rank(clustered_fixes) or []
                else:
                    fixes = []

                # -------- Stage 22: Boost using success history --------
                try:
                    fixes = self.fix_tracker.boost_fixes(fixes)
                except Exception as e:
                    log_error(f"[STAGE22] Fix boost failed → {e}", request_id=request_id)

                # -------- Stage 23: Policy Filter --------
                try:
                    fixes = self.policy_engine.apply(fixes)
                except Exception as e:
                    log_error(f"[STAGE23] Policy failed → {e}", request_id=request_id)

                # -------- Stage 23: Predictive Scoring --------
                try:
                    fixes = self.predictive_engine.score(fixes)
                except Exception as e:
                    log_error(f"[STAGE23] Prediction failed → {e}", request_id=request_id)

                # -------- Stage 23: Risk Analysis --------
                try:
                    fixes = self.risk_analyzer.analyze(fixes)
                    fixes = self.risk_analyzer.adjust_confidence(fixes)
                except Exception as e:
                    log_error(f"[STAGE23] Risk analysis failed → {e}", request_id=request_id)
                
            
                
                # 🔥 LIMIT FIX EXPLOSION (CRITICAL)
                TOP_K = 5
                MIN_CONFIDENCE = 60

                filtered_fixes = []

                for f in fixes:
                    if not isinstance(f, dict):
                        continue

                    confidence = f.get("confidence", 0)

                    if confidence >= MIN_CONFIDENCE:
                        filtered_fixes.append(f)

                # keep only top-k
                fixes = filtered_fixes[:TOP_K]
                
                # -------- Stage 24: Refactor + Optimize --------
                try:
                    fixes = self.refactor_engine.refactor(fixes)
                    fixes = self.optimizer.optimize(fixes)
                except Exception as e:
                    log_error(f"[STAGE24] Optimization failed → {e}", request_id=request_id)

                # -------- Stage 23: Exploration --------
                try:
                    fixes = self.explorer.expand(fixes)
                except Exception as e:
                    log_error(f"[STAGE23] Exploration failed → {e}", request_id=request_id)

                # -------- Strategy --------
                strategy = self.strategy_selector.select(fixes)
                
                if strategy == "stop":
                    fixes = []

                log_info(f"[DEBUGGER] Strategy → {strategy}", request_id=request_id)

                # -------- Stage 23: Strategy Memory --------
                try:
                    self.strategy_memory.store(strategy, fixes)
                except Exception as e:
                    log_error(f"[STAGE23] Strategy memory failed → {e}", request_id=request_id)

            except Exception as e:
                log_error(f"[DEBUGGER] Intelligence pipeline failed → {e}", request_id=request_id)


            # ---------------- Pattern Learning ----------------
            pattern_block = self.patterns.build_injection_block()

            # ---------------- Learning ----------------
            learning_signals = {}

            try:
                learning_signals = self.learning.build_signals()
            except Exception as e:
                log_error(f"[DEBUGGER] Learning failed → {e}", request_id=request_id)
    
            # ✅ FIXED: always defined
            context_block = pattern_block or ""
            
            if root_causes:
                context_block += "\n\nROOT CAUSES DETECTED:\n"
                for rc in root_causes[:3]:
                    context_block += f"- {rc.get('root_cause')}\n"

            # ---------------- LLM DEBUG ----------------
            if self.llm:

                if learning_signals.get("priority"):
                    context_block += "\n\nHIGH PRIORITY ISSUES:\n"
                    for p in learning_signals["priority"][:3]:
                        context_block += f"- {p.get('error')}\n"

                llm_result = self.v1.debug(
                    project_path,
                    all_errors,
                    project_context=context_block,
                    request_id=request_id
                )
                
                if isinstance(llm_result, dict):
                    diagnoses = llm_result.get("diagnoses", [])
                    if not isinstance(diagnoses, list):
                        diagnoses = []

                    for d in diagnoses:
                        code_fix = d.get("code")
                        if isinstance(code_fix, str) and code_fix.strip():
                            fixes.append({
                                "file": d.get("file"),
                                "fix": code_fix.strip(),
                                "type": "llm_fix",
                                "confidence": 80,
                                "action": "modify"
                            })
                    
            # ---------------- Memory ----------------
            for err in all_errors[:20]:
                try:
                    msg = err.get("message")
                    if isinstance(msg, str) and msg.strip():
                        self.memory.store(msg, None)
                except Exception:
                    pass
            
            # ALSO STORE NORMALIZED SIGNALS
            for nerr in normalized_errors[:20]:
                try:
                    if isinstance(nerr, dict):
                        msg = f"{nerr.get('type')}:{nerr.get('entity')}"
                    else:
                        msg = str(nerr)

                    if msg and isinstance(msg, str):
                        self.memory.store(msg, None)
                except Exception:
                    pass
            
            # ---------------- Stage 25: Autonomous Evolution ----------------
            try:
                state = self.system_monitor.evaluate(all_errors, fixes)

                tasks = self.task_generator.generate(state)

                if tasks and (all_errors or fixes):
                    self.autonomous_loop.run(
                        state=state,
                        tasks=tasks,
                        context={
                            "errors": all_errors,
                            "fixes": fixes
                        }
                    )

            except Exception as e:
                log_error(f"[STAGE25] Autonomous loop failed → {e}", request_id=request_id)

            log_info("[DEBUGGER] Fixes prepared (deferred apply)", request_id=request_id)
                    
            

            # -------- FORMAT RESULT --------
            formatted = self.codegen_bridge.format_result({
                "errors": all_errors,
                "fixes": fixes
            })

            self.planner_feedback.process({
                "errors": all_errors if isinstance(all_errors, list) else [],
                "fixes": fixes if isinstance(fixes, list) else []
            })
            

            log_info(
                f"[DEBUGGER] Completed → {len(all_errors)} errors, {len(fixes)} fixes",
                request_id=request_id
            )

            print("DEBUG FIXES:", len(fixes))
            
            return formatted

        except Exception as e:
            log_error(f"[DEBUGGER] analyze failed → {e}", request_id=request_id)
            return {
                "issues": ["Debugger failed"],
                "fixes": [],
                "meta": {"error": True}
            }

    
    def analyze(self, project_path, files=None, features=None, request_id=None):
        """
        Stage-11+ Controlled Self-Healing Loop Wrapper
        """
        try:
            log_info("[DEBUGGER] Starting SELF-HEAL LOOP", request_id=request_id)

            result =  self.self_heal.run(
                project_path,
                files=files,
                features=features,
                request_id=request_id
            )
            
            return {
                "issues": result.get("final_state", {}).get("errors", []),
                "fixes": result.get("final_state", {}).get("fixes", []),
                "meta": result
            }

        except Exception as e:
            log_error(f"[DEBUGGER] analyze wrapper failed → {e}", request_id=request_id)

            return self._single_pass(
                project_path,
                files=files,
                features=features,
                request_id=request_id
            )


        
    def apply_fixes(self, project_path, fixes, request_id=None):
        try:
            return self.patcher.apply(project_path, fixes, request_id=request_id)
        except Exception as e:
            log_error(f"[DEBUGGER] apply_fixes failed → {e}", request_id=request_id)
            return []

    def _load_project_files(self, project_path, files, request_id=None):
        from .stages.v1.file_handler import resolve_path, read_file

        results = []

        if not isinstance(files, list):
            return results

        for item in files:
            if not isinstance(item, dict):
                continue

            file_path = item.get("file")
            if not file_path:
                continue

            try:
                full_path = resolve_path(project_path, file_path)
            except Exception:
                continue

            if not full_path:
                continue

            code = read_file(full_path, file_path, request_id)
            if code is None:
                continue

            results.append({
                "file": file_path,
                "code": code
            })

        return results

    def _deduplicate(self, errors):
        seen = set()
        unique = []

        for e in errors:
            if not isinstance(e, dict):
                continue
            key = (
                e.get("type"),
                str(e.get("message")).lower().strip(),
                e.get("file"),
                e.get("line")
            )
            if key not in seen:
                seen.add(key)
                unique.append(e)

        return unique
    
    # -------- Stage 24 Agent Handlers --------

    def _agent_syntax(self, context):
        task = context.get("task", {})
        file_path = task.get("file")
        code = task.get("code")

        errors = []
        try:
            errors.extend(self.v1.syntax_checker.check(file_path, code))
        except Exception:
            pass

        return {
            "errors": errors,
            "fixes": []
        }

    def _agent_semantic(self, context):
        task = context.get("task", {})
        return {
            "errors": self.semantic.check(task.get("file"), task.get("code")),
            "fixes": []
        }

    def _agent_runtime(self, context):
        task = context.get("task", {})
        project_path = context.get("project_path")

        try:
            entry = task.get("file")
            if not entry:
                return {"errors": [], "fixes": []}

            result = self.runtime.execute(
                project_path,
                entry
            )

            return {"errors": [result] if result else [], "fixes": []}

        except Exception:
            return {"errors": [], "fixes": []}

    def _agent_dependency(self, context):
        project_files = context.get("project_files") or []

        return {
            "errors": self.dependency_checker.check(project_files),
            "fixes": []
        }

    def _agent_test(self, context):
        project_path = context.get("project_path")

        try:
            result = self.test_runner.run(project_path)

            failures = self.test_analyzer.analyze(
                (result.get("output") or "") + "\n" + (result.get("error") or "")
            )

            return {
                "errors": failures,
                "fixes": []
            }

        except Exception:
            return {
                "errors": [],
                "fixes": []
            }
        
    def _scheduler_handler(self, project_path, files=None, features=None):
        try:
            result = self.analyze(
                project_path,
                files=files,
                features=features
            )

            errors = result.get("issues", [])
            fixes = result.get("fixes", [])
            success = len(errors) == 0
            
            # -------- Stage 22: Record outcome --------
            try:
                self.fix_tracker.record(errors, fixes, success=success)
            except Exception as e:
                log_error(f"[STAGE22] Fix tracking failed → {e}")

            try:
                self.self_evolution.learn(errors, fixes, success=success)
            except Exception:
                pass

            return result

        except Exception as e:
            log_error(f"[SCHEDULER_HANDLER] Failed → {e}")
            return {"issues": [], "fixes": []}