use anchor_lang::prelude::*;

declare_id!("Fg6PaFpoGXkYsidMpWxTWqkT5zqH5qX1uWZgGx6FQx");

const MAX_URI_LEN: usize = 200;
const AUTHOR_REWARD: u64 = 10;
const AUDITOR_REWARD: u64 = 3;

#[program]
pub mod info_hub {
    use super::*;

    pub fn submit_content(
        ctx: Context<SubmitContent>,
        content_hash: [u8; 32],
        content_type: u8,
        uri: String,
    ) -> Result<()> {
        require!(
            uri.as_bytes().len() <= MAX_URI_LEN,
            InfoHubError::UriTooLong
        );
        require!(content_type <= 1, InfoHubError::InvalidContentType);

        let clock = Clock::get()?;
        let record = &mut ctx.accounts.content_record;

        record.content_hash = content_hash;
        record.content_type = content_type;
        record.author = ctx.accounts.author.key();
        record.auditor = Pubkey::default();
        record.status = ContentStatus::Pending as u8;
        record.created_at = clock.unix_timestamp;
        record.decided_at = 0;
        record.uri = uri;

        emit!(ContentSubmitted {
            content_hash,
            author: record.author,
            content_type,
            created_at: record.created_at,
        });

        Ok(())
    }

    pub fn review_content(ctx: Context<ReviewContent>, approve: bool) -> Result<()> {
        let clock = Clock::get()?;
        let record = &mut ctx.accounts.content_record;

        require!(
            record.status == ContentStatus::Pending as u8,
            InfoHubError::NotPending
        );

        record.auditor = ctx.accounts.auditor.key();
        record.status = if approve {
            ContentStatus::Approved as u8
        } else {
            ContentStatus::Rejected as u8
        };
        record.decided_at = clock.unix_timestamp;

        if approve {
            let author_points = &mut ctx.accounts.author_points;
            if author_points.owner == Pubkey::default() {
                author_points.owner = record.author;
            }
            require!(
                author_points.owner == record.author,
                InfoHubError::PointsOwnerMismatch
            );
            author_points.points = author_points
                .points
                .checked_add(AUTHOR_REWARD)
                .ok_or(InfoHubError::MathOverflow)?;

            let auditor_points = &mut ctx.accounts.auditor_points;
            if auditor_points.owner == Pubkey::default() {
                auditor_points.owner = ctx.accounts.auditor.key();
            }
            require!(
                auditor_points.owner == ctx.accounts.auditor.key(),
                InfoHubError::PointsOwnerMismatch
            );
            auditor_points.points = auditor_points
                .points
                .checked_add(AUDITOR_REWARD)
                .ok_or(InfoHubError::MathOverflow)?;
        }

        emit!(ContentReviewed {
            content_hash: record.content_hash,
            auditor: record.auditor,
            approved: approve,
            decided_at: record.decided_at,
        });

        Ok(())
    }
}

#[derive(Accounts)]
#[instruction(content_hash: [u8; 32])]
pub struct SubmitContent<'info> {
    #[account(mut)]
    pub author: Signer<'info>,

    #[account(
        init,
        payer = author,
        space = ContentRecord::SPACE,
        seeds = [b"content", &content_hash],
        bump
    )]
    pub content_record: Account<'info, ContentRecord>,

    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct ReviewContent<'info> {
    #[account(mut)]
    pub auditor: Signer<'info>,

    #[account(
        mut,
        seeds = [b"content", &content_record.content_hash],
        bump
    )]
    pub content_record: Account<'info, ContentRecord>,

    /// Author points PDA (init if needed) paid by auditor for demo simplicity.
    #[account(
        init_if_needed,
        payer = auditor,
        space = PointsAccount::SPACE,
        seeds = [b"points", content_record.author.as_ref()],
        bump
    )]
    pub author_points: Account<'info, PointsAccount>,

    /// Auditor points PDA (init if needed) paid by auditor.
    #[account(
        init_if_needed,
        payer = auditor,
        space = PointsAccount::SPACE,
        seeds = [b"points", auditor.key().as_ref()],
        bump
    )]
    pub auditor_points: Account<'info, PointsAccount>,

    pub system_program: Program<'info, System>,
}

#[account]
pub struct ContentRecord {
    pub content_hash: [u8; 32],
    pub content_type: u8,
    pub author: Pubkey,
    pub auditor: Pubkey,
    pub status: u8,
    pub created_at: i64,
    pub decided_at: i64,
    pub uri: String,
}

impl ContentRecord {
    pub const SPACE: usize = 8  // discriminator
        + 32                   // content_hash
        + 1                    // content_type
        + 32                   // author
        + 32                   // auditor
        + 1                    // status
        + 8                    // created_at
        + 8                    // decided_at
        + 4 + MAX_URI_LEN;     // uri string
}

#[account]
pub struct PointsAccount {
    pub owner: Pubkey,
    pub points: u64,
}

impl PointsAccount {
    pub const SPACE: usize = 8 + 32 + 8;
}

#[repr(u8)]
pub enum ContentStatus {
    Pending = 0,
    Approved = 1,
    Rejected = 2,
}

#[event]
pub struct ContentSubmitted {
    pub content_hash: [u8; 32],
    pub author: Pubkey,
    pub content_type: u8,
    pub created_at: i64,
}

#[event]
pub struct ContentReviewed {
    pub content_hash: [u8; 32],
    pub auditor: Pubkey,
    pub approved: bool,
    pub decided_at: i64,
}

#[error_code]
pub enum InfoHubError {
    #[msg("URI too long")]
    UriTooLong,
    #[msg("Invalid content type")]
    InvalidContentType,
    #[msg("Content record is not pending")]
    NotPending,
    #[msg("Points account owner mismatch")]
    PointsOwnerMismatch,
    #[msg("Math overflow")]
    MathOverflow,
}

