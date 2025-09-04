"""
Conversation Thread Analysis using LangChain

Analyzes email conversation threads to extract all student questions and build
comprehensive context for RAG verification. Called at the start of outbound
email processing to enhance the customer_query parameter.
"""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel, Field

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import RunnablePassthrough, RunnableLambda
from langchain_core.messages import HumanMessage, AIMessage

from app.config.settings import Settings

logger = logging.getLogger(__name__)
settings = Settings()


class StudentQuestion(BaseModel):
    """Student question extracted from conversation"""
    question: str = Field(description="The student's question")
    category: str = Field(description="Question category: fee, placement, course, schedule, admission, financial_aid, technical, general")
    priority: str = Field(description="Priority: high, medium, low")


class QuestionList(BaseModel):
    """List of questions extracted from a message"""
    questions: List[StudentQuestion] = Field(description="All questions found in the message")


class ThreadSummary(BaseModel):
    """Summary of conversation thread analysis"""
    all_questions: List[str] = Field(description="All student questions in chronological order")
    question_categories: List[str] = Field(description="Categories of questions asked")
    conversation_summary: str = Field(description="Brief summary of the conversation flow")


class ConversationThreadAnalyzer:
    """
    LangChain-based analyzer for email conversation threads.
    
    Extracts student questions and builds enhanced context for RAG verification.
    Uses LangChain chains and structured output for reliable processing.
    """
    
    def __init__(self):
        """Initialize analyzer with LangChain components"""
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.1,
            api_key=settings.OPENAI_API_KEY
        )
        
        # Create structured output parsers
        self.question_parser = PydanticOutputParser(pydantic_object=QuestionList)
        self.summary_parser = PydanticOutputParser(pydantic_object=ThreadSummary)
        
        # Build LangChain chains
        self.question_extraction_chain = self._build_question_extraction_chain()
        self.thread_analysis_chain = self._build_thread_analysis_chain()
        
        logger.info("ConversationThreadAnalyzer initialized")
    
    def _build_question_extraction_chain(self):
        """Build LangChain chain for extracting questions from student messages"""
        
        prompt = ChatPromptTemplate.from_template("""
        Extract ALL questions and information requests from this student message.
        
        Look for:
        - Direct questions (What is...? How much...? When...?)
        - Implicit requests (I need to know about..., Tell me about...)
        - Information seeking (I'm interested in...)
        
        Categorize each question:
        - fee: Cost, pricing, payment questions
        - placement: Job assistance, career support
        - course: Curriculum, program content
        - schedule: Timing, batches, flexibility
        - admission: Enrollment, eligibility
        - financial_aid: Scholarships, discounts
        - technical: Platform, access issues
        - general: Other questions
        
        Priority levels:
        - high: Urgent, decision-critical
        - medium: Standard inquiry
        - low: Casual question
        
        Student Message: {message}
        
        {format_instructions}
        """)
        
        return (
            {"message": RunnablePassthrough(), "format_instructions": RunnableLambda(lambda _: self.question_parser.get_format_instructions())}
            | prompt
            | self.llm
            | self.question_parser
        )
    
    def _build_thread_analysis_chain(self):
        """Build LangChain chain for analyzing complete conversation thread"""
        
        prompt = ChatPromptTemplate.from_template("""
        Analyze this email conversation thread between a student and support agent.
        
        Extract:
        1. All student questions in chronological order
        2. Categories of questions asked
        3. Brief conversation flow summary
        
        Focus on what the student is asking about, not the agent responses.
        
        Conversation Thread:
        {thread_content}
        
        {format_instructions}
        """)
        
        return (
            {"thread_content": RunnablePassthrough(), "format_instructions": RunnableLambda(lambda _: self.summary_parser.get_format_instructions())}
            | prompt
            | self.llm
            | self.summary_parser
        )
    
    async def extract_questions_from_message(self, message_content: str) -> List[StudentQuestion]:
        """
        Extract questions from a single student message using LangChain chain.
        
        Args:
            message_content: Student message text
            
        Returns:
            List of StudentQuestion objects
        """
        try:
            result = await self.question_extraction_chain.ainvoke(message_content)
            return result.questions
        except Exception as e:
            logger.error(f"Failed to extract questions: {str(e)}")
            return []
    
    async def analyze_thread(self, thread_context: str) -> ThreadSummary:
        """
        Analyze complete conversation thread using LangChain chain.
        
        Args:
            thread_context: Raw thread context string
            
        Returns:
            ThreadSummary with conversation analysis
        """
        try:
            result = await self.thread_analysis_chain.ainvoke(thread_context)
            return result
        except Exception as e:
            logger.error(f"Failed to analyze thread: {str(e)}")
            return ThreadSummary(
                all_questions=[],
                question_categories=[],
                conversation_summary="Analysis failed"
            )
    
    def _parse_thread_messages(self, thread_context: str) -> List[Dict[str, Any]]:
        """
        Parse thread context into structured messages.
        
        Args:
            thread_context: Raw thread context string
            
        Returns:
            List of message dictionaries
        """
        if not thread_context:
            return []
        
        messages = []
        lines = thread_context.split('\n')
        current_message = ""
        current_sender = "unknown"
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Detect sender changes
            if any(keyword in line.lower() for keyword in ["from:", "to:", "student:", "agent:", "support:"]):
                # Save previous message
                if current_message.strip():
                    messages.append({
                        "content": current_message.strip(),
                        "sender_type": current_sender,
                        "timestamp": datetime.now(timezone.utc)
                    })
                
                # Determine new sender
                current_sender = "student" if any(keyword in line.lower() for keyword in ["student", "customer"]) else "agent"
                current_message = ""
            else:
                current_message += line + "\n"
        
        # Add final message
        if current_message.strip():
            messages.append({
                "content": current_message.strip(),
                "sender_type": current_sender,
                "timestamp": datetime.now(timezone.utc)
            })
        
        return messages
    
    async def enhance_customer_query(self, original_query: str, thread_context: str) -> str:
        """
        Enhance customer query with full conversation context.
        
        This is the main method called from _process_outbound_email to enhance
        the customer_query parameter before RAG verification.
        
        Args:
            original_query: Original customer query extracted from thread
            thread_context: Full conversation thread context
            
        Returns:
            Enhanced query string with complete conversation context
        """
        try:
            if not thread_context or not thread_context.strip():
                return original_query
            
            # Analyze the complete thread
            thread_summary = await self.analyze_thread(thread_context)
            
            if not thread_summary.all_questions:
                return original_query
            
            # Build enhanced context
            enhanced_parts = [
                "CONVERSATION CONTEXT:",
                f"Original Query: {original_query}",
                "",
                "ALL STUDENT QUESTIONS IN THREAD:",
            ]
            
            for i, question in enumerate(thread_summary.all_questions, 1):
                enhanced_parts.append(f"{i}. {question}")
            
            enhanced_parts.extend([
                "",
                f"QUESTION CATEGORIES: {', '.join(thread_summary.question_categories)}",
                "",
                f"CONVERSATION FLOW: {thread_summary.conversation_summary}",
                "",
                "VERIFICATION FOCUS:",
                "Verify the agent response addresses all student questions comprehensively.",
                "Check factual accuracy of all claims made in response to these questions."
            ])
            
            enhanced_query = "\n".join(enhanced_parts)
            
            logger.info(f"Enhanced customer query with {len(thread_summary.all_questions)} questions from conversation thread")
            return enhanced_query
            
        except Exception as e:
            logger.error(f"Failed to enhance customer query: {str(e)}")
            return original_query
    
    async def extract_subject_areas(self, thread_context: str) -> List[str]:
        """
        Extract subject areas from conversation thread for RAG verification.
        
        Args:
            thread_context: Full conversation thread context
            
        Returns:
            List of subject area strings
        """
        try:
            if not thread_context:
                return ["general"]
            
            thread_summary = await self.analyze_thread(thread_context)
            
            # Map categories to subject areas
            category_mapping = {
                "fee": "pricing",
                "placement": "career_services",
                "course": "curriculum", 
                "schedule": "scheduling",
                "admission": "admissions",
                "financial_aid": "financial_aid",
                "technical": "technical",
                "general": "general"
            }
            
            subject_areas = []
            for category in thread_summary.question_categories:
                subject_area = category_mapping.get(category, "general")
                if subject_area not in subject_areas:
                    subject_areas.append(subject_area)
            
            return subject_areas if subject_areas else ["general"]
            
        except Exception as e:
            logger.error(f"Failed to extract subject areas: {str(e)}")
            return ["general"]
