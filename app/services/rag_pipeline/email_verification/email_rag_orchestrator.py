"""
Email RAG Orchestrator
Handles RAG verification for outbound support emails.
Moved from agent_orchestration/classify.py for better separation of concerns.
"""

import logging
import re
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime

# RAG Pipeline Components
from app.services.core.pipeline_orchestrator import PipelineOrchestrator
from app.api.models.request_models import SupportVerificationRequest, VerificationLevel
from app.services.rag_pipeline.conversation_thread_analyzer import ConversationThreadAnalyzer

logger = logging.getLogger(__name__)


class EmailRAGOrchestrator:
    """
    Orchestrates RAG verification for outbound support emails.
    
    This class handles:
    - Thread context extraction and analysis
    - RAG verification pipeline execution
    - Subject area identification
    - Result formatting for database storage
    """
    
    def __init__(self):
        """Initialize the email RAG orchestrator."""
        self.conversation_analyzer = ConversationThreadAnalyzer()
        self.pipeline_orchestrator = PipelineOrchestrator()
        logger.info("Email RAG Orchestrator initialized")
    
    async def verify_outbound_email(
        self,
        support_response: str,
        customer_context: str,
        email_subject: str,
        email_id: str
    ) -> Dict[str, Any]:
        """
        Main entry point for outbound email RAG verification.
        
        Args:
            support_response: The email body (agent's response)
            customer_context: Full email thread context
            email_subject: Email subject line
            email_id: Email identifier for logging
            
        Returns:
            Dictionary with RAG verification results
        """
        logger.info(f"Starting RAG verification for outbound email {email_id}")
        
        try:
            # Step 1: Extract customer query and context from thread
            customer_query, conversation_context = await self._extract_thread_context(
                customer_context, email_subject, support_response
            )
            
            # Step 2: Run RAG verification pipeline
            rag_results = await self._run_rag_verification(
                support_response=support_response,
                customer_query=customer_query,
                conversation_context=conversation_context,
                email_id=email_id
            )
            
            logger.info(f"RAG verification completed for email {email_id}: "
                       f"Overall score: {rag_results.get('overall_score', 0)}, "
                       f"Status: {rag_results.get('verification_status', 'unknown')}")
            
            return rag_results
            
        except Exception as e:
            logger.error(f"Error in RAG verification for email {email_id}: {str(e)}")
            # Return minimal error result
            return {
                'overall_score': 0.0,
                'verification_status': 'ERROR',
                'factual_accuracy_score': 0.0,
                'compliance_score': 0.0,
                'error': str(e),
                'processing_time_ms': 0,
                'total_claims': 0,
                'verified_claims': 0,
                'unverified_claims': 0,
                'insufficient_evidence_claims': 0,
                'claim_verifications': [],
                'compliance_violations': 0,
                'compliance_recommendations': 0,
                'feedback_summary': f"Error during verification: {str(e)}",
                'improvement_suggestions': [],
                'model_versions': {}
            }
    
    async def _extract_thread_context(
        self, 
        thread_context: str, 
        subject: str, 
        body: str
    ) -> Tuple[str, str]:
        """
        Extract customer query and conversation context from email thread.
        
        IMPORTANT: For outbound email verification:
        - Customer Query: The second-to-last message (customer's question we're responding to)
        - Support Response: The last message (our response being verified - passed as 'body')
        - Context: All messages before the customer query
        
        Args:
            thread_context: Full email thread context
            subject: Email subject
            body: Current email body (support response - chronologically last)
            
        Returns:
            Tuple of (customer_query, conversation_context)
        """
        try:
            if not thread_context:
                customer_query = subject or "General inquiry"
                conversation_context = ""
                logger.info("No thread context provided, using subject as customer query")
                return customer_query, conversation_context
            
            # Parse thread and sort chronologically (existing logic)
            emails_in_thread = self._parse_email_thread_chronologically(thread_context)
            
            if len(emails_in_thread) >= 2:
                # Extract basic customer query (second-to-last email)
                basic_customer_query = emails_in_thread[-2].get('body', subject)
                
                # All messages before the customer query as context
                context_messages = emails_in_thread[:-2]
                conversation_context = self._format_conversation_context(context_messages)
                
                # Enhance customer query using conversation analysis
                enhanced_customer_query = await self.conversation_analyzer.enhance_customer_query(
                    basic_customer_query,
                    thread_context
                )
                
                logger.info(f"Enhanced customer query with conversation analysis")
                return enhanced_customer_query, conversation_context
            
            elif len(emails_in_thread) == 1:
                customer_query = subject or "General inquiry"
                conversation_context = ""
                logger.info("Single email in thread, using subject as customer query")
            else:
                customer_query = subject or "General inquiry"
                conversation_context = ""
                logger.warning("No emails parsed from thread context")
            
            return customer_query, conversation_context
            
        except Exception as e:
            logger.error(f"Error in thread context analysis: {str(e)}")
            # Fallback to basic extraction
            return subject or "General inquiry", ""
    
    def _parse_email_thread_chronologically(self, thread_context) -> List[Dict[str, Any]]:
        """
        Parse email thread text into individual email messages sorted chronologically.
        
        Args:
            thread_context: Raw thread text with chronological message data (string or list)
            
        Returns:
            List of email dictionaries sorted chronologically (oldest first)
        """
        emails = []
        
        try:
            # Handle different input types
            if thread_context is None:
                return emails
            
            if isinstance(thread_context, list):
                # If it's already a list, convert to expected format
                if not thread_context:
                    return emails
                
                # Convert list of dicts to string format
                if isinstance(thread_context[0], dict):
                    # List of email dicts
                    for i, email_dict in enumerate(thread_context):
                        emails.append({
                            'body': email_dict.get('body', ''),
                            'sender': email_dict.get('from', ''),
                            'subject': email_dict.get('subject', ''),
                            'date': email_dict.get('date', ''),
                            'order': i
                        })
                    return emails
                else:
                    # List of strings, join them
                    thread_context = "\n---\n".join(str(item) for item in thread_context)
            
            if not isinstance(thread_context, str):
                # Convert to string if it's not already
                thread_context = str(thread_context)
            
            # Split thread context by message separators
            message_blocks = thread_context.split("---\n")
            
            for i, block in enumerate(message_blocks):
                if not block.strip():
                    continue
                
                # Extract message components
                lines = block.strip().split('\n')
                msg_data = {
                    'body': '',
                    'sender': 'unknown',
                    'date': '',
                    'subject': '',
                    'order': i
                }
                
                # Parse header lines and body
                body_lines = []
                in_body = False
                
                for line in lines:
                    line = line.strip()
                    if line.startswith('From: '):
                        msg_data['sender'] = line[6:].strip()
                    elif line.startswith('Date: '):
                        msg_data['date'] = line[6:].strip()
                    elif line.startswith('Subject: '):
                        msg_data['subject'] = line[9:].strip()
                    elif line == '' and not in_body:
                        in_body = True  # Empty line indicates start of body
                    elif in_body or (not line.startswith(('From:', 'Date:', 'Subject:'))):
                        body_lines.append(line)
                
                msg_data['body'] = '\n'.join(body_lines).strip()
                
                # Only add if we have meaningful content
                if len(msg_data['body']) > 10:
                    emails.append(msg_data)
            
            # Sort by date if available, otherwise by order
            emails.sort(key=lambda x: (x.get('date', ''), x.get('order', 0)))
            
            logger.info(f"Parsed {len(emails)} messages from thread context")
            
        except Exception as e:
            logger.error(f"Error parsing email thread chronologically: {str(e)}")
            # Fallback to simple parsing
            emails = self._parse_email_thread_fallback(thread_context)
        
        return emails

    def _parse_email_thread_fallback(self, thread_context: str) -> List[Dict[str, Any]]:
        """
        Fallback parser for email thread text when structured parsing fails.

        Args:
            thread_context: Raw thread text

        Returns:
            List of email dictionaries with sender, body, timestamp
        """
        emails = []

        try:
            # Split by common email separators
            # Look for patterns like "From:", "On [date]", "-----Original Message-----"
            email_separators = [
                r'From:.*?<.*?>',
                r'On.*?wrote:',
                r'-----Original Message-----',
                r'________________________________',
                r'> On.*?wrote:',
            ]

            # Split the thread into individual emails
            parts = [thread_context]
            for separator in email_separators:
                new_parts = []
                for part in parts:
                    new_parts.extend(re.split(separator, part, flags=re.IGNORECASE | re.MULTILINE))
                parts = [p.strip() for p in new_parts if p.strip()]

            # Extract meaningful content from each part
            for i, part in enumerate(parts):
                if len(part) > 20:  # Filter out very short fragments
                    emails.append({
                        'body': part.strip(),
                        'order': i,
                        'sender': self._extract_sender_from_text(part),
                        'date': ''
                    })

            # Sort by order (oldest first)
            emails.sort(key=lambda x: x['order'])

            logger.info(f"Fallback parser extracted {len(emails)} messages")

        except Exception as e:
            logger.error(f"Error in fallback email thread parsing: {str(e)}")
            # Final fallback: treat entire context as single email
            emails = [{'body': thread_context, 'order': 0, 'sender': 'unknown', 'date': ''}]

        return emails

    def _extract_sender_from_text(self, email_text: str) -> str:
        """Extract sender information from email text."""
        # Look for email patterns
        email_pattern = r'[\w\.-]+@[\w\.-]+\.\w+'
        emails = re.findall(email_pattern, email_text)

        if emails:
            return emails[0]

        # Look for "From:" patterns
        from_pattern = r'From:\s*([^\n\r]+)'
        from_match = re.search(from_pattern, email_text, re.IGNORECASE)

        if from_match:
            return from_match.group(1).strip()

        return 'unknown'

    def _format_conversation_context(self, context_messages: List[Dict[str, Any]]) -> str:
        """Format previous messages into conversation context."""
        if not context_messages:
            return ""

        formatted_context = "Previous conversation:\n\n"

        for i, msg in enumerate(context_messages):
            sender = msg.get('sender', 'unknown')
            body = msg.get('body', '')

            # Truncate very long messages
            if len(body) > 500:
                body = body[:500] + "..."

            formatted_context += f"Message {i+1} from {sender}:\n{body}\n\n"

        return formatted_context

    async def _run_rag_verification(
        self,
        support_response: str,
        customer_query: str,
        conversation_context: str,
        email_id: str
    ) -> Dict[str, Any]:
        """
        Run the complete RAG verification pipeline for outbound email.

        Args:
            support_response: The email body (agent's response)
            customer_query: Extracted customer question
            conversation_context: Previous conversation history
            email_id: Email identifier for logging

        Returns:
            Dictionary with RAG verification results
        """
        logger.info(f"Running RAG verification for email {email_id}")

        try:
            # Create verification request
            verification_request = SupportVerificationRequest(
                support_response=support_response,
                customer_query=customer_query,
                verification_level=VerificationLevel.STANDARD,  # Use STANDARD for email verification
                include_suggestions=True,
                agent_id=f"email_agent_{email_id}",
                ticket_id=email_id,
                subject_areas=self._extract_subject_areas(customer_query, support_response),
                min_accuracy_score=0.7,  # Appropriate threshold for STANDARD verification
                require_source_citation=True
            )

            # Add conversation context to the request if available
            if conversation_context:
                # Note: The current SupportVerificationRequest doesn't have a context field
                # The RAG system will use customer_query for context
                logger.info(f"Conversation context available: {len(conversation_context)} characters")

            # Run verification pipeline
            verification_result = await self.pipeline_orchestrator.verify_response(
                verification_request,
                email_id
            )

            # Extract key metrics
            rag_results = {
                'overall_score': verification_result.overall_score,
                'verification_status': verification_result.verification_status.value,
                'factual_accuracy_score': verification_result.factual_accuracy.overall_score,
                'compliance_score': verification_result.guideline_compliance.overall_score,
                'total_claims': verification_result.factual_accuracy.total_claims,
                'verified_claims': verification_result.factual_accuracy.verified_claims,
                'unverified_claims': verification_result.factual_accuracy.unverified_claims,
                'insufficient_evidence_claims': verification_result.factual_accuracy.insufficient_evidence_claims,
                'claim_verifications': [
                    {
                        'claim_text': cv.claim_text,
                        'status': cv.status.value,
                        'confidence': cv.confidence,
                        'explanation': cv.explanation
                    }
                    for cv in verification_result.claim_verifications
                ],
                'compliance_violations': len(verification_result.guideline_compliance.violations),
                'compliance_recommendations': len(verification_result.guideline_compliance.recommendations),
                'feedback_summary': verification_result.feedback_summary,
                'improvement_suggestions': verification_result.improvement_suggestions,
                'processing_time_ms': verification_result.processing_time_ms,
                'model_versions': verification_result.model_versions
            }

            logger.info(f"RAG verification completed for {email_id}: "
                       f"Overall score: {rag_results['overall_score']}, "
                       f"Status: {rag_results['verification_status']}")

            return rag_results

        except Exception as e:
            logger.error(f"Error in RAG verification for {email_id}: {str(e)}")
            # Return minimal error result
            return {
                'overall_score': 0.0,
                'verification_status': 'ERROR',
                'factual_accuracy_score': 0.0,
                'compliance_score': 0.0,
                'error': str(e),
                'processing_time_ms': 0,
                'total_claims': 0,
                'verified_claims': 0,
                'unverified_claims': 0,
                'insufficient_evidence_claims': 0,
                'claim_verifications': [],
                'compliance_violations': 0,
                'compliance_recommendations': 0,
                'feedback_summary': f"Error during verification: {str(e)}",
                'improvement_suggestions': [],
                'model_versions': {}
            }

    def _extract_subject_areas(self, customer_query: str, support_response: str) -> List[str]:
        """
        Extract relevant subject areas from customer query and response.
        Only returns valid subject areas as defined in the Pydantic model.

        Args:
            customer_query: Customer's question
            support_response: Agent's response

        Returns:
            List of relevant subject areas (only valid ones)
        """
        # Define subject area keywords - ONLY VALID AREAS
        # Valid areas: data_science, web_development, placement_assistance, fees,
        # assessment, certification, instructors, support_guidelines, course_catalog, general
        subject_keywords = {
            'data_science': ['data science', 'machine learning', 'ml', 'ai', 'analytics', 'python', 'statistics'],
            'web_development': ['web development', 'html', 'css', 'javascript', 'react', 'node', 'frontend', 'backend'],
            'placement_assistance': ['placement', 'job', 'career', 'interview', 'resume', 'hiring', 'employment'],
            'fees': ['fee', 'cost', 'price', 'payment', 'installment', 'scholarship', 'discount', 'refund'],
            'assessment': ['test', 'exam', 'quiz', 'assessment', 'evaluation', 'grade', 'score'],
            'certification': ['certificate', 'certification', 'credential', 'diploma', 'degree'],
            'instructors': ['instructor', 'teacher', 'mentor', 'faculty', 'trainer'],
            'support_guidelines': ['policy', 'guideline', 'rule', 'procedure', 'process', 'support'],
            'course_catalog': ['course', 'curriculum', 'syllabus', 'module', 'chapter', 'content', 'topics', 'catalog']
        }

        # Combine query and response for analysis
        combined_text = f"{customer_query} {support_response}".lower()

        # Find matching subject areas
        relevant_areas = []
        for area, keywords in subject_keywords.items():
            if any(keyword in combined_text for keyword in keywords):
                relevant_areas.append(area)

        # Default to general if no specific areas found
        if not relevant_areas:
            relevant_areas = ['general']

        return relevant_areas
