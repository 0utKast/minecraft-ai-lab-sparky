package io.github.outkast.sparky;

/**
 * Per-player progression and alert state for S.P.A.R.K.Y. during a session.
 */
public final class SparkyPlayerState {
	public boolean greeted;
	public boolean gotWood;
	public boolean gotCraftingTable;
	public boolean gotPickaxe;
	public boolean gotStoneOrCoal;
	public boolean gotShelterPrep;
	public boolean warnedDusk;
	public boolean muted;
	public int joinDelayTicks = 2;
	public int proactiveCooldownEvals = 0;
	public int lowHealthCooldownTicks;
	public int lowFoodCooldownTicks;

	/**
	 * Resets milestone flags and timers so the player can replay the Stage 0 guide.
	 */
	public void resetProgress() {
		this.greeted = false;
		this.gotWood = false;
		this.gotCraftingTable = false;
		this.gotPickaxe = false;
		this.gotStoneOrCoal = false;
		this.gotShelterPrep = false;
		this.warnedDusk = false;
		this.joinDelayTicks = 1;
		this.proactiveCooldownEvals = 0;
		this.lowHealthCooldownTicks = 0;
		this.lowFoodCooldownTicks = 0;
	}
}
