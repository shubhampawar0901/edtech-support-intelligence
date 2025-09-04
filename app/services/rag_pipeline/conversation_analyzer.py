"""
Conversation Thread Analysis using LangChain

This module provides conversation-level analysis for email threads using LangChain's
latest structured output capabilities and conversation memory management.

Key Features:
- Extract student questions from conversation threads
- Track which questions are addressed by agent responses  
- Build comprehensive context for RAG verification
- Use LangChain's structured output for reliable parsing
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, MessagesState, START

from app.config.settings import Settings

logger = logging.getLogger(__name__)
settings = Settings()


class StudentQuestion(BaseModel):
    """Represents a student question extracted from conversation"""
    question_text: str = Field(description="The exact question asked by the student")
    question_type: str = Field(description="Type of question: fee_inquiry, placement_query, course_details, schedule_query, admission_process, financial_aid_query, technical_support, general_inquiry")
    priority: str = Field(description="Priority level: high, medium, low")
    confidence: float = Field(description="Confidence score from 0.0 to 1.0")


class QuestionExtraction(BaseModel):
    """Container for all questions extracted from a message"""
    questions: List[StudentQuestion] = Field(description="List of all questions found in the message")


class ResponseCoverage(BaseModel):
    """Analysis of which questions are covered by an agent response"""
    question_index: int = Field(description="Index of the question being analyzed")
    coverage_status: str = Field(description="Coverage status: fully_addressed, partially_addressed, not_addressed")
    explanation: str = Field(description="Explanation of why this question has this coverage status")


class CoverageAnalysis(BaseModel):
    """Complete coverage analysis for all questions"""
    coverage_results: List[ResponseCoverage] = Field(description="Coverage analysis for each question")


class ThreadAnalysisResult(BaseModel):
    """Complete analysis result for an email thread"""
    total_questions: int = Field(description="Total number of student questions found")
    addressed_questions: int = Field(description="Number of questions that are fully addressed")
    partially_addressed_questions: int = Field(description="Number of questions that are partially addressed")
    unanswered_questions: int = Field(description="Number of questions that remain unanswered")
    completeness_score: float = Field(description="Overall conversation completeness score from 0.0 to 1.0")
    question_types: List[str] = Field(description="List of question types found in the conversation")


class ConversationAnalyzer:
    """
    LangChain-based conversation analyzer for email threads.
    
    Uses structured output and conversation memory to analyze entire email threads
    and determine which student questions are addressed by agent responses.
    """
    
    def __init__(self):
        """Initialize the analyzer with LangChain components"""
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.1,  # Low temperature for consistent analysis
            api_key=settings.OPENAI_API_KEY
        )
        
        # Set up structured output chains
        self.question_extractor = self._create_question_extractor()
        self.coverage_analyzer = self._create_coverage_analyzer()
        
        # Initialize conversation memory
        self.memory = MemorySaver()
        self.conversation_graph = self._create_conversation_graph()
        
        logger.info("ConversationAnalyzer initialized with LangChain components")
    
    def _create_question_extractor(self):
        """Create LangChain chain for extracting questions from student messages"""
        system_prompt = """You are an expert at analyzing student inquiries to educational institutions.
        
        Extract ALL questions and requests from the student's message. Look for:
        - Direct questions (What is...? How much...? When...?)
        - Implicit requests (I need to know about..., Tell me about...)
        - Information seeking statements (I'm interested in...)
        
        Classify each question by type:
        - fee_inquiry: Questions about costs, pricing, fees
        - placement_query: Questions about job assistance, career support
        - course_details: Questions about curriculum, program content
        - schedule_query: Questions about timing, batches, flexibility
        - admission_process: Questions about enrollment, eligibility
        - financial_aid_query: Questions about scholarships, payment plans
        - technical_support: Questions about platform, access issues
        - general_inquiry: General questions or information requests
        
        Set priority based on urgency and importance:
        - high: Urgent decisions, deadlines, critical information
        - medium: Standard inquiries, general information
        - low: Casual questions, nice-to-have information
        """
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("human", "Extract all questions from this student message:\n\n{message}")
        ])
        
        return prompt | self.llm.with_structured_output(QuestionExtraction)
    
    def _create_coverage_analyzer(self):
        """Create LangChain chain for analyzing response coverage"""
        system_prompt = """You are an expert at analyzing whether agent responses address student questions.
        
        For each student question, determine if the agent's response provides:
        - fully_addressed: Complete, accurate answer that fully resolves the question
        - partially_addressed: Some relevant information but incomplete or unclear
        - not_addressed: No relevant information provided for this question
        
        Be precise - only mark as addressed if the response actually provides useful information.
        Consider context and completeness of the answer.
        """
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("human", """Analyze this agent response against these student questions:

Agent Response: {response}

Student Questions:
{questions}

For each question (by index), determine coverage status and explain why.""")
        ])
        
        return prompt | self.llm.with_structured_output(CoverageAnalysis)
    
    def _create_conversation_graph(self):
        """Create LangGraph for managing conversation state"""
        def process_message(state: MessagesState):
            """Process a single message in the conversation"""
            # This is a simple pass-through for now
            # Can be extended for more complex conversation logic
            return {"messages": state["messages"]}
        
        # Create the graph
        workflow = StateGraph(MessagesState)
        workflow.add_node("process", process_message)
        workflow.add_edge(START, "process")
        
        return workflow.compile(checkpointer=self.memory)
    
    async def extract_questions_from_message(self, message_content: str, message_id: str) -> List[StudentQuestion]:
        """
        Extract all questions from a single student message.
        
        Args:
            message_content: The student's message text
            message_id: Unique identifier for the message
            
        Returns:
            List of StudentQuestion objects found in the message
        """
        try:
            logger.debug(f"Extracting questions from message {message_id}")
            
            result = await self.question_extractor.ainvoke({"message": message_content})
            
            logger.info(f"Extracted {len(result.questions)} questions from message {message_id}")
            return result.questions
            
        except Exception as e:
            logger.error(f"Failed to extract questions from message {message_id}: {str(e)}")
            return []
    
    async def analyze_response_coverage(self, agent_response: str, questions: List[StudentQuestion]) -> List[ResponseCoverage]:
        """
        Analyze which student questions are addressed by an agent response.
        
        Args:
            agent_response: The agent's response text
            questions: List of student questions to check against
            
        Returns:
            List of ResponseCoverage objects indicating coverage status
        """
        if not questions:
            return []
        
        try:
            # Format questions for analysis
            questions_text = "\n".join([
                f"{i}. {q.question_text} (Type: {q.question_type}, Priority: {q.priority})"
                for i, q in enumerate(questions)
            ])
            
            result = await self.coverage_analyzer.ainvoke({
                "response": agent_response,
                "questions": questions_text
            })
            
            logger.info(f"Analyzed coverage for {len(questions)} questions")
            return result.coverage_results
            
        except Exception as e:
            logger.error(f"Failed to analyze response coverage: {str(e)}")
            return []
    
    async def analyze_conversation_thread(self, thread_messages: List[Dict[str, Any]]) -> ThreadAnalysisResult:
        """
        Analyze complete email thread to extract questions and track coverage.
        
        Args:
            thread_messages: List of message dictionaries with keys:
                - content: message text
                - sender_type: "student" or "agent"
                - timestamp: message timestamp
                - message_id: unique message identifier
                
        Returns:
            ThreadAnalysisResult with complete conversation analysis
        """
        logger.info(f"Analyzing conversation thread with {len(thread_messages)} messages")
        
        all_questions = []
        addressed_questions = []
        partially_addressed_questions = []
        question_types = set()
        
        try:
            # Create conversation thread ID for memory
            thread_id = f"thread_{datetime.now(timezone.utc).timestamp()}"
            config = {"configurable": {"thread_id": thread_id}}
            
            # Process each message in the thread
            for message in thread_messages:
                if message.get("sender_type") == "student":
                    # Extract questions from student message
                    questions = await self.extract_questions_from_message(
                        message["content"],
                        message["message_id"]
                    )
                    all_questions.extend(questions)
                    
                    # Track question types
                    for q in questions:
                        question_types.add(q.question_type)
                    
                    # Add to conversation memory
                    await self.conversation_graph.ainvoke(
                        {"messages": [HumanMessage(content=message["content"])]},
                        config
                    )
                
                elif message.get("sender_type") == "agent":
                    # Analyze which questions this response addresses
                    if all_questions:
                        coverage_results = await self.analyze_response_coverage(
                            message["content"],
                            all_questions
                        )
                        
                        # Update question status based on coverage
                        for coverage in coverage_results:
                            if coverage.question_index < len(all_questions):
                                if coverage.coverage_status == "fully_addressed":
                                    addressed_questions.append(all_questions[coverage.question_index])
                                elif coverage.coverage_status == "partially_addressed":
                                    partially_addressed_questions.append(all_questions[coverage.question_index])
                    
                    # Add to conversation memory
                    await self.conversation_graph.ainvoke(
                        {"messages": [AIMessage(content=message["content"])]},
                        config
                    )
            
            # Calculate metrics
            total_questions = len(all_questions)
            addressed_count = len(addressed_questions)
            partial_count = len(partially_addressed_questions)
            unanswered_count = total_questions - addressed_count - partial_count
            
            # Calculate completeness score (full weight for addressed, half weight for partial)
            if total_questions > 0:
                completeness_score = (addressed_count + (partial_count * 0.5)) / total_questions
            else:
                completeness_score = 1.0
            
            result = ThreadAnalysisResult(
                total_questions=total_questions,
                addressed_questions=addressed_count,
                partially_addressed_questions=partial_count,
                unanswered_questions=unanswered_count,
                completeness_score=completeness_score,
                question_types=list(question_types)
            )
            
            logger.info(f"Thread analysis complete: {addressed_count}/{total_questions} questions addressed, "
                       f"completeness score: {completeness_score:.2f}")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to analyze conversation thread: {str(e)}")
            # Return empty result on error
            return ThreadAnalysisResult(
                total_questions=0,
                addressed_questions=0,
                partially_addressed_questions=0,
                unanswered_questions=0,
                completeness_score=0.0,
                question_types=[]
            )
    
    async def build_rag_context(self, thread_messages: List[Dict[str, Any]], current_response: str) -> str:
        """
        Build comprehensive RAG context from conversation thread.
        
        Args:
            thread_messages: Complete conversation thread
            current_response: Current agent response being verified
            
        Returns:
            Formatted context string for RAG verification
        """
        try:
            # Analyze the thread
            analysis = await self.analyze_conversation_thread(thread_messages)
            
            # Extract all student questions
            all_questions = []
            for message in thread_messages:
                if message.get("sender_type") == "student":
                    questions = await self.extract_questions_from_message(
                        message["content"],
                        message["message_id"]
                    )
                    all_questions.extend([q.question_text for q in questions])
            
            # Build context
            context_parts = [
                "CONVERSATION THREAD ANALYSIS:",
                f"Total Student Questions: {analysis.total_questions}",
                f"Addressed Questions: {analysis.addressed_questions}",
                f"Partially Addressed: {analysis.partially_addressed_questions}",
                f"Unanswered Questions: {analysis.unanswered_questions}",
                f"Completeness Score: {analysis.completeness_score:.2f}",
                f"Question Types: {', '.join(analysis.question_types)}",
                "",
                "ALL STUDENT QUESTIONS IN THREAD:"
            ]
            
            for i, question in enumerate(all_questions, 1):
                context_parts.append(f"{i}. {question}")
            
            context_parts.extend([
                "",
                "CURRENT AGENT RESPONSE:",
                current_response,
                "",
                "VERIFICATION FOCUS:",
                "Verify all claims in the agent response against available documentation.",
                "Pay special attention to addressing all student questions comprehensively."
            ])
            
            return "\n".join(context_parts)
            
        except Exception as e:
            logger.error(f"Failed to build RAG context: {str(e)}")
            return f"Error building context: {str(e)}"
