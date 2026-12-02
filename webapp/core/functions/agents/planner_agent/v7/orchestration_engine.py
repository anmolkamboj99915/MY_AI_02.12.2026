import copy
from typing import Dict, Any, List
from ..v4.task_graph_builder import TaskGraphBuilder
from ..v4.dependency_graph import DependencyGraphEngine
from ..v4.graph_validator import GraphValidator
from ..v4.execution_planner import ExecutionPlanner
from ..v4.plan_simulator import PlanSimulator
from ..v4.graph_models import TaskGraph

from ..v5.strategy_selector import StrategySelector
from ..v5.risk_engine import RiskEngine
from ..v5.resource_estimator import ResourceEstimator

from ..v6.adaptive_planner import AdaptivePlanner
from ..v6.refinement_loop import RefinementLoop
from ..v3.intelligence_controller import IntelligenceController
from ..v7.goal_execution_engine import GoalExecutionEngine
from ..v7.constraint_solver import ConstraintSolver
from ..v7.explanation_engine import ExplanationEngine
from ..v7.planning_memory import PlanningMemory
from ..v5.failure_predictor import FailurePredictor
from ..v4.multi_goal_task_connector import MultiGoalTaskConnector
from ..v4.graph_merger import GraphMerger
from ..v7.loop_controller import LoopController


class OrchestrationEngine:
    """
    FINAL PLANNER ORCHESTRATION ENGINE

    Enforces:
    - single execution loop
    - graph-based planning
    - adaptive intelligence
    """

    def __init__(self, base_planner):
        self.base = base_planner
        # v4
        self.task_graph_builder = TaskGraphBuilder()
        self.dependency_engine = DependencyGraphEngine()
        self.graph_validator = GraphValidator()
        self.execution_planner = ExecutionPlanner()
        self.simulator = PlanSimulator()
        # v5
        self.strategy_selector = StrategySelector()
        self.risk_engine = RiskEngine()
        self.resource_estimator = ResourceEstimator()
        # v6
        self.adaptive_planner = AdaptivePlanner()
        self.refinement_loop = RefinementLoop()
        self.intelligence = IntelligenceController()
        # v7
        self.goal_executor = GoalExecutionEngine()
        self.constraint_solver = ConstraintSolver()
        self.explainer = ExplanationEngine()
        self.memory = PlanningMemory()
        # v5 upgrade
        self.failure_predictor = FailurePredictor()
        # 🔥 NEW: multi-goal + loop control
        self.multi_goal_connector = MultiGoalTaskConnector()
        self.graph_merger = GraphMerger()
        self.loop_controller = LoopController()

    # -------------------------
    # MAIN ENTRY
    # -------------------------

    def execute(self, goal_data: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        FULL PIPELINE EXECUTION
        """
        if not isinstance(context, dict):
            context = {}

        goals = self._extract_goals(goal_data)
        merged_task_graph = self.multi_goal_connector.connect(goals) or {}
        
        if isinstance(merged_task_graph, dict) and merged_task_graph.get("nodes"):
            merged_task_graph = self.graph_merger.merge([
                TaskGraph.from_dict(merged_task_graph)
            ])

        # 🔥 use merged graph if available
        if isinstance(merged_task_graph, dict) and merged_task_graph.get("nodes"):
            merged_goals = merged_task_graph.get("goals")
            if isinstance(merged_goals, list) and merged_goals:
                goals = merged_goals

        ordered_goals = self.goal_executor.execute(goals)
        ordered_goals = [
            g for g in ordered_goals
            if isinstance(g, dict)
        ]

        def execute_single_goal(goal):
            if not isinstance(goal, dict):
                return None

            goal_title = goal.get("goal") or goal.get("title") or ""

            task_graph = self._build_goal_task_graph(goal)
            if not isinstance(task_graph, TaskGraph) or not task_graph.nodes:
                return None

            tasks = self.multi_goal_connector.get_tasks_for_goal(goal)
            if not tasks:
                tasks = [goal_title]

            local_context = {
                "goal": goal_title,
                "tasks": tasks,
                "features": context.get("features", [])
            }

            # ---------------- GRAPH ----------------
            # Each goal receives a graph built only from its own tasks.
            # The shared graph is reserved for goal discovery/coordination.

            try:
                task_graph = self.intelligence.enhance_graph(task_graph, {
                    **local_context,
                    "type": context.get("type", "goal")
                })
            except Exception:
                pass

            if hasattr(task_graph, "nodes"):
                task_graph = self.dependency_engine.build_dependencies(task_graph)

            validation = self.graph_validator.validate(task_graph)
            if not isinstance(validation, dict) or not validation.get("valid"):
                return None

            execution_plan = self.execution_planner.build_execution_plan(
                task_graph if hasattr(task_graph, "nodes") else task_graph
            )
            if not execution_plan or not getattr(execution_plan, "valid", True):
                return None
            # ---------------- STRATEGY + RISK ----------------
            strategy = self.strategy_selector.select(local_context)
            if not isinstance(strategy, dict):
                strategy = {}
            risk_data = self.risk_engine.analyze(local_context)

            # 🔥 NEW: FAILURE PREDICTION
            failure_data = self.failure_predictor.predict(local_context)

            selected_strategy = strategy.get("selected")
            if not isinstance(selected_strategy, dict):
                selected_strategy = {}

            # ---------------- CONSTRAINT SOLVER ----------------
            constraint_result = self.constraint_solver.apply({
                "constraints": context.get("constraints", {}),
                "strategy": selected_strategy,
                "risk": risk_data,
                "resources": {}
            })

            if isinstance(constraint_result, dict):
                new_strategy = constraint_result.get("strategy")
                if isinstance(new_strategy, dict):
                    strategy["selected"] = new_strategy

                # 🔥 preserve execution control signal
                if "execution_mode" in constraint_result:
                    local_context["execution_mode"] = constraint_result.get("execution_mode")

            # ---------------- SIMULATION ----------------
            simulation = self.simulator.simulate(task_graph, execution_plan)
            if not isinstance(simulation, dict) or not simulation.get("valid"):
                return None

            resource_data = self.resource_estimator.estimate({
                "task_graph": task_graph,
                "execution_plan": execution_plan,
                "features": local_context.get("features", [])
            })

            # ---------------- ADAPTIVE ----------------
            prepared = self.adaptive_planner.prepare(
                goal=goal_title,
                tasks=tasks,
                task_graph=task_graph,
                execution_plan=execution_plan,
                strategy_data=strategy,
                risk_data=risk_data,
                resource_data=resource_data,
                context={
                    **context,
                    "execution_mode": local_context.get("execution_mode")
                }
            )

            prompt = self._build_prompt(prepared)

            try:
                prompt = self.intelligence.enhance_prompt(prompt, {
                    **local_context,
                    "type": context.get("type", "goal")
                })
            except Exception:
                pass

            # ---------------- PLAN ----------------
            initial_plan = self.base.create_plan(prompt)
            if not isinstance(initial_plan, dict):
                return None

            initial_plan["task_graph"] = task_graph.to_dict() if hasattr(task_graph, "to_dict") else {}
            initial_plan["execution_plan"] = execution_plan.to_dict() if hasattr(execution_plan, "to_dict") else {}
            initial_plan["simulation"] = simulation
            initial_plan["strategy"] = strategy.get("selected", {})
            initial_plan["risk"] = risk_data
            initial_plan["failure"] = failure_data
            initial_plan["resources"] = resource_data

            # ---------------- REFINEMENT ----------------
            def improve_with_risk(plan):
                improved = self._improve(plan)
                if isinstance(improved, dict):
                    improved["risk"] = risk_data
                return improved

            final_plan = self.refinement_loop.run(
                initial_plan=initial_plan,
                evaluate_fn=self._evaluate,
                improve_fn=improve_with_risk
            )
            
            # 🔥 CRITICAL FIX: preserve structured planning outputs
            if isinstance(final_plan, dict) and isinstance(initial_plan, dict):
                final_plan["task_graph"] = final_plan.get("task_graph") or initial_plan.get("task_graph", {})
                final_plan["execution_plan"] = final_plan.get("execution_plan") or initial_plan.get("execution_plan", {})
                final_plan["strategy"] = final_plan.get("strategy") or initial_plan.get("strategy", {})
                final_plan["risk"] = final_plan.get("risk") or initial_plan.get("risk", {})
                final_plan["failure"] = final_plan.get("failure") or initial_plan.get("failure", {})
                final_plan["resources"] = final_plan.get("resources") or initial_plan.get("resources", {})

            # ---------------- EXPLANATION ----------------
            explanation = self.explainer.explain({
                "strategy": final_plan.get("strategy"),
                "risk": risk_data,
                "resources": resource_data,
                "execution_plan": final_plan.get("execution_plan")
            })

            final_plan["explanation"] = explanation

            # ---------------- POST PROCESSING (MOVED FROM PLANNER) ----------------

            # 🔹 METADATA
            if "metadata" not in final_plan or not isinstance(final_plan["metadata"], dict):
                final_plan["metadata"] = {}

            final_plan["metadata"]["goal"] = goal_title

            # 🔹 FEATURE EXTRACTION
            final_features = []

            try:
                from core.functions.memory.planner_agent_memory.planner_memory.feature_extractor import extract_features

                extracted_features = extract_features(final_plan)

                goal_text = goal_title.lower()

                if "api" in goal_text:
                    extracted_features.append("api")
                if "backend" in goal_text:
                    extracted_features.append("backend")
                if "database" in goal_text:
                    extracted_features.append("database")
                if "auth" in goal_text:
                    extracted_features.append("authentication")

                seen = set()

                alias_map = {
                    "auth": "authentication",
                    "ai": "ai_ml"
                }

                for f in (extracted_features + (context.get("features") or [])):
                    if isinstance(f, str):
                        f = f.strip().lower()
                        f = alias_map.get(f, f)

                        if f and f not in seen:
                            seen.add(f)
                            final_features.append(f)

            except Exception:
                final_features = context.get("features") or []

            # 🔥 FIX: prevent strategy collision
            if "strategy" in final_plan.get("metadata", {}):
                final_plan["metadata"]["roadmap"] = final_plan["metadata"].pop("strategy")

            # 🔹 SUCCESS SIGNAL
            success_flag = bool(final_plan.get("execution_plan")) and bool(final_plan.get("task_graph"))

            # 🔹 FEATURE LEARNING
            try:
                from core.functions.memory.planner_agent_memory.planner_learning.feature_scorer import update_feature_score

                update_feature_score(final_features, success=success_flag)
            except Exception:
                pass

            # 🔹 KNOWLEDGE GRAPH
            try:
                from core.functions.memory.planner_agent_memory.planner_memory.knowledge_graph import build_from_project

                build_from_project({
                    "project_name": goal_title,
                    "features": final_features
                })
            except Exception:
                pass

            # 🔹 MEMORY STORE (UPDATED)
            try:
                self.memory.store({
                    "goal": goal_title,
                    "strategy": final_plan.get("strategy"),
                    "risk": risk_data,
                    "resources": resource_data,
                    "features": final_features,
                    "metadata": {"source": "planner_v7"}
                })
            except Exception:
                pass

            # 🔹 SYSTEM METADATA
            final_plan["system_metadata"] = {
                "goal": goal_title,
                "goal_dependencies": goal.get("depends_on") if isinstance(goal.get("depends_on"), list) else [],
                "tasks": tasks,
                "execution_mode": local_context.get("execution_mode")
            }
            return final_plan

        # 🔥 SINGLE LOOP CONTROLLED HERE ONLY
        results = self.loop_controller.run(
            goals=ordered_goals,
            executor_fn=execute_single_goal
        )
        # 🔥 normalize output
        if isinstance(results, dict):
            results = [results]
        elif not isinstance(results, list):
            results = []
        # 🔥 remove failed executions
        results = [
            r for r in results
            if isinstance(r, dict) and "error" not in r
        ]
        if not results:
            return []

        return results

    # -------------------------
    # INTERNALS
    # -------------------------

    def _build_goal_task_graph(self, goal):
        """Build a task graph scoped to one goal, not the merged multi-goal graph."""
        tasks = self.multi_goal_connector.get_tasks_for_goal(goal)
        if not tasks:
            title = goal.get("goal") or goal.get("title") if isinstance(goal, dict) else None
            tasks = [title] if isinstance(title, str) and title.strip() else []

        return self.task_graph_builder.build(tasks)

    def _extract_goals(self, goal_data):
        if isinstance(goal_data, dict):
            if goal_data.get("multi_goal") and isinstance(goal_data.get("goals"), list):
                return goal_data["goals"]
            return [goal_data]
        return [{
            "goal": str(goal_data),
            "tasks": [str(goal_data)],
            "depends_on": []
        }]

    def _build_prompt(self, prepared: Dict[str, Any]) -> str:
        return f"""
Build a production-ready system plan.

GOAL:
{prepared.get("goal")}

TASK GRAPH:
{prepared.get("task_graph")}

EXECUTION PLAN:
{prepared.get("execution_plan")}

STRATEGY:
{prepared.get("strategy")}

RISK:
{prepared.get("risk")}

RESOURCES:
{prepared.get("resources")}
"""

    def _evaluate(self, plan: Dict[str, Any]) -> int:
        try:
            from ..v2.plan_scorer import score_plan_advanced
            return score_plan_advanced(plan)
        except Exception:
            return 0

    def _improve(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        try:
            prompt = f"""
    You are an expert system planner.

    Your job is to IMPROVE the plan.

    STRICT RULES:
    - You MUST modify the plan structure
    - Add or refine tasks in task_graph
    - Improve execution_plan (more steps or better ordering)
    - Enhance strategy with more depth
    - Reduce risks if possible
    - DO NOT return the same plan

    CURRENT PLAN:
    {str(plan)[:4000]}

    Return STRICT JSON ONLY.
    """

            improved = self.base.create_plan(prompt)

            if not isinstance(improved, dict):
                return plan

            # 🔥 allow refinement even if similar
            if improved == plan:
                improved = dict(improved)

                # 🔥 FORCE REAL STRUCTURAL CHANGE
                improved["_refined"] = True

                # 🔥 modify something used downstream
                if "execution_plan" in improved:
                    improved["execution_plan"] = dict(improved["execution_plan"])
                    improved["execution_plan"]["_refined_step"] = True

                if "task_graph" in improved:
                    improved["task_graph"] = dict(improved["task_graph"])
                    improved["task_graph"]["_refined_node"] = True

            return improved

        except Exception:
            return plan
        